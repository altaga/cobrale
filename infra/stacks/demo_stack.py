"""CDK stack de la demo pública: la página Next.js en una Lambda (imagen de contenedor)
detrás de un API Gateway HTTP. No depende de ningún servicio fuera de AWS.

CDK construye la imagen desde demo-prod/web, la publica en ECR y la conecta a la Lambda.
La configuración (URL de la tienda de prueba y secreto del puente firmado) vive en un secreto de Secrets
Manager que el comercio carga a mano; el template no contiene ningún valor.
"""

from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    CfnOutput,
    Duration,
    RemovalPolicy,
    aws_apigatewayv2 as apigwv2,
    aws_apigatewayv2_integrations as integrations,
    aws_ecr_assets as ecr_assets,
    aws_lambda as _lambda,
    aws_logs as logs,
    aws_secretsmanager as secretsmanager,
)
from constructs import Construct

WEB_DIR = Path(__file__).resolve().parents[2] / "demo-prod" / "web"


class CodiWpDemoStack(cdk.Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        config_secret = secretsmanager.Secret(
            self,
            "DemoConfigSecret",
            secret_name="codi-gateway-woo-web-config",
            description="Demo CoDi Gateway WooCommerce: JSON con la configuración de la página (cargar manualmente)",
        )

        log_group = logs.LogGroup(
            self,
            "DemoLogs",
            log_group_name="/aws/lambda/codi-woo-web",
            retention=logs.RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.DESTROY,
        )

        web_fn = _lambda.DockerImageFunction(
            self,
            "DemoWebFunction",
            function_name="codi-woo-web",
            code=_lambda.DockerImageCode.from_image_asset(
                str(WEB_DIR),
                platform=ecr_assets.Platform.LINUX_AMD64,
            ),
            architecture=_lambda.Architecture.X86_64,
            memory_size=1024,
            timeout=Duration.seconds(28),
            environment={"DEMO_CONFIG_SECRET_ID": config_secret.secret_name},
            log_group=log_group,
        )
        # La Lambda solo puede leer su propio secreto.
        config_secret.grant_read(web_fn)

        # El Host que ve Next.js es el mismo que ve el navegador: las Server Actions se validan
        # con la regla estándar de mismo origen, sin excepciones.
        api = apigwv2.HttpApi(
            self,
            "DemoApi",
            api_name="codi-woo-web",
            default_integration=integrations.HttpLambdaIntegration("DemoWebIntegration", web_fn),
        )
        # Límite de frecuencia en el stage por defecto (protección contra abuso).
        if api.default_stage is not None:
            cfn_stage = api.default_stage.node.default_child
            if isinstance(cfn_stage, apigwv2.CfnStage):
                cfn_stage.default_route_settings = apigwv2.CfnStage.RouteSettingsProperty(
                    throttling_burst_limit=40,
                    throttling_rate_limit=20,
                )

        CfnOutput(self, "DemoUrl", value=api.url or "", description="URL pública de la demo")
        CfnOutput(self, "DemoConfigSecretName", value=config_secret.secret_name, description="Secreto con la configuración de la demo")
