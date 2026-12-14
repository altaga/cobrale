"""CoDi Gateway para WooCommerce — stack de CDK (instalable por cada comercio).

Diseño:
- Sin nombres fijos de recursos: varias instalaciones pueden coexistir en una misma cuenta.
- Sin región fija: la región la define el entorno de despliegue (CDK_DEFAULT_REGION).
- Las llaves de Pey (API y webhook) viven en Secrets Manager. El stack crea los secretos
  vacíos; el comercio carga su valor con ``aws secretsmanager put-secret-value``.
- Sin CORS: el plugin llama al backend desde el servidor PHP, no desde el navegador.
- Límite de tasa en el stage, DynamoDB con PITR y el recurso se retiene al borrar el stack.
"""

from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Duration,
    RemovalPolicy,
    aws_apigateway as apigw,
    aws_cloudwatch as cw,
    aws_cloudwatch_actions as cw_actions,
    aws_dynamodb as ddb,
    aws_lambda as _lambda,
    aws_logs as logs,
    aws_secretsmanager as secretsmanager,
    aws_sns as sns,
    aws_sns_subscriptions as sns_subs,
)
from constructs import Construct

LAMBDAS_DIR = str((Path(__file__).resolve().parents[2] / "lambdas").as_posix())
PEY_API_BASE = "https://api.pey.mx"
THROTTLE_RATE_PER_SECOND = 20
THROTTLE_BURST = 40


class CodiWpStack(cdk.Stack):
    def __init__(self, scope: Construct, construct_id: str, *, alarm_email: str | None = None, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        table = ddb.Table(
            self,
            "ChargesTable",
            partition_key=ddb.Attribute(name="PK", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="SK", type=ddb.AttributeType.STRING),
            billing_mode=ddb.BillingMode.PAY_PER_REQUEST,
            encryption=ddb.TableEncryption.AWS_MANAGED,
            point_in_time_recovery_specification=ddb.PointInTimeRecoverySpecification(
                point_in_time_recovery_enabled=True
            ),
            removal_policy=RemovalPolicy.RETAIN,
            time_to_live_attribute="ttl",
        )
        table.add_global_secondary_index(
            index_name="GSI-NumRef",
            partition_key=ddb.Attribute(name="numRef", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="SK", type=ddb.AttributeType.STRING),
            projection_type=ddb.ProjectionType.ALL,
        )
        table.add_global_secondary_index(
            index_name="GSI-PeyQrId",
            partition_key=ddb.Attribute(name="peyQrId", type=ddb.AttributeType.STRING),
            projection_type=ddb.ProjectionType.ALL,
        )

        pey_secret = secretsmanager.Secret(
            self,
            "PeyApiKeySecret",
            description="API key de Pey del comercio (se carga con put-secret-value; no se guarda en el código).",
        )
        webhook_secret = secretsmanager.Secret(
            self,
            "PeyWebhookSecret",
            description="Secreto de firma Standard Webhooks de Pey (whsec_...).",
        )

        shared_env = {
            "CHARGES_TABLE": table.table_name,
            "PEY_API_BASE": PEY_API_BASE,
            "PEY_SECRET_ID": pey_secret.secret_name,
            "PEY_WEBHOOK_SECRET_ID": webhook_secret.secret_name,
        }

        def make_fn(logical_id: str, handler: str) -> _lambda.Function:
            log_group = logs.LogGroup(
                self,
                f"{logical_id}Logs",
                retention=logs.RetentionDays.THREE_MONTHS,
                removal_policy=RemovalPolicy.DESTROY,
            )
            fn = _lambda.Function(
                self,
                logical_id,
                runtime=_lambda.Runtime.PYTHON_3_12,
                handler=handler,
                code=_lambda.Code.from_asset(LAMBDAS_DIR, exclude=["__pycache__", "*.pyc", ".venv"]),
                timeout=Duration.seconds(15),
                memory_size=256,
                environment=shared_env,
                log_group=log_group,
            )
            table.grant_read_write_data(fn)
            return fn

        whoami_fn = make_fn("WhoamiFn", "whoami.handler.handler")
        create_charge_fn = make_fn("CreateChargeFn", "create_charge.handler.handler")
        get_status_fn = make_fn("GetStatusFn", "get_status.handler.handler")
        webhook_fn = make_fn("WebhookPeyFn", "webhook_pey.handler.handler")

        pey_secret.grant_read(whoami_fn)
        pey_secret.grant_read(create_charge_fn)
        pey_secret.grant_read(get_status_fn)  # conciliación
        webhook_secret.grant_read(whoami_fn)
        webhook_secret.grant_read(webhook_fn)

        api = apigw.RestApi(
            self,
            "CodiWpApi",
            description="CoDi Gateway para WordPress/WooCommerce — API de cobros CoDi",
            deploy_options=apigw.StageOptions(
                throttling_rate_limit=THROTTLE_RATE_PER_SECOND,
                throttling_burst_limit=THROTTLE_BURST,
                metrics_enabled=True,
            ),
        )

        api.root.add_resource("whoami").add_method("GET", apigw.LambdaIntegration(whoami_fn))

        charges = api.root.add_resource("charges")
        charges.add_method("POST", apigw.LambdaIntegration(create_charge_fn))
        single = charges.add_resource("{chargeId}")
        single.add_method("GET", apigw.LambdaIntegration(get_status_fn))

        api.root.add_resource("webhook").add_resource("pey").add_method(
            "POST", apigw.LambdaIntegration(webhook_fn)
        )

        alarm_topic = sns.Topic(self, "AlarmTopic")
        if alarm_email:
            alarm_topic.add_subscription(sns_subs.EmailSubscription(alarm_email))
        for fn in [whoami_fn, create_charge_fn, get_status_fn, webhook_fn]:
            alarm = cw.Alarm(
                self,
                f"{fn.node.id}Errors",
                metric=fn.metric_errors(period=Duration.minutes(5)),
                threshold=1,
                evaluation_periods=1,
                comparison_operator=cw.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
                treat_missing_data=cw.TreatMissingData.NOT_BREACHING,
            )
            alarm.add_alarm_action(cw_actions.SnsAction(alarm_topic))

        cdk.CfnOutput(self, "ApiUrl", value=api.url, description="URL base de la API (pegar en el plugin)")
        cdk.CfnOutput(self, "WebhookUrl", value=f"{api.url}webhook/pey", description="Registrar en Pey como endpoint de webhook")
        cdk.CfnOutput(self, "TableName", value=table.table_name)
        cdk.CfnOutput(self, "PeyApiKeySecretName", value=pey_secret.secret_name)
        cdk.CfnOutput(self, "PeyWebhookSecretName", value=webhook_secret.secret_name)
