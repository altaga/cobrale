"""Servidor de la tienda de prueba: EC2 t4g.small en la red por defecto + CloudFront.

No es parte del entregable. Usa recursos L1 para no consultar la cuenta al sintetizar
(sin rol de lookup) y no crea launch templates.
"""

import shutil
import tempfile
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    aws_cloudfront as cloudfront,
    aws_cloudfront_origins as origins,
    aws_ec2 as ec2,
    aws_iam as iam,
    aws_logs as logs,
    aws_s3_assets as assets,
    aws_secretsmanager as secretsmanager,
)

HERE = Path(__file__).resolve().parent
NAME = "codi-gateway-woo-store"
# Lista administrada por AWS con las IP de CloudFront hacia el origen (us-east-1).
CLOUDFRONT_PREFIX_LIST = "pl-3b927c52"


def bundle() -> str:
    """Reúne en una carpeta temporal lo único que viaja al servidor."""
    out = Path(tempfile.mkdtemp(prefix="codi-store-"))
    for name in ("run.sh", "boot.sh", "solo-prueba.conf"):
        # Saltos de línea de Linux aunque el repo esté en Windows.
        (out / name).write_bytes((HERE / "server" / name).read_bytes().replace(b"\r\n", b"\n"))
    (out / "init.sh").write_bytes((HERE.parent / "init.sh").read_bytes().replace(b"\r\n", b"\n"))
    shutil.copytree(HERE.parent / "mu-plugins", out / "mu-plugins")
    (out / "dist").mkdir()
    shutil.copy(HERE.parents[1] / "plugin" / "dist" / "codi-gateway-woo-1.4.0.zip", out / "dist")
    return str(out)


class StoreStack(cdk.Stack):
    def __init__(self, scope, construct_id, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        secret = secretsmanager.Secret(
            self,
            "Config",
            secret_name=NAME,
            description="Tienda de prueba CoDi: llave de comercio, secreto del puente y contraseñas",
        )
        log_group = logs.LogGroup(
            self,
            "BootLog",
            log_group_name=f"/aws/lambda/{NAME}-boot",
            retention=logs.RetentionDays.TWO_WEEKS,
            removal_policy=cdk.RemovalPolicy.DESTROY,
        )
        files = assets.Asset(self, "Files", path=bundle())

        role = iam.Role(self, "ServerRole", assumed_by=iam.ServicePrincipal("ec2.amazonaws.com"))
        secret.grant_read(role)
        files.grant_read(role)
        log_group.grant(role, "logs:CreateLogStream", "logs:PutLogEvents")
        profile = iam.CfnInstanceProfile(self, "Profile", roles=[role.role_name])

        # Sin VpcId: queda en la red por defecto. Solo CloudFront alcanza el puerto 80; sin SSH.
        group = ec2.CfnSecurityGroup(
            self,
            "WebOnlyFromCloudFront",
            group_description="HTTP solo desde CloudFront",
            security_group_ingress=[
                ec2.CfnSecurityGroup.IngressProperty(
                    ip_protocol="tcp", from_port=80, to_port=80, source_prefix_list_id=CLOUDFRONT_PREFIX_LIST
                )
            ],
        )

        user_data = cdk.Fn.sub(
            "\n".join(
                [
                    "#!/bin/bash",
                    "set -eu",
                    "export AWS_REGION=${AWS::Region} AWS_DEFAULT_REGION=${AWS::Region}",
                    "export SECRET_ID=${SecretId} LOG_GROUP=${LogGroupName}",
                    "mkdir -p /opt/codi && cd /opt/codi",
                    "aws s3 cp s3://${Bucket}/${Key} files.zip",
                    "python3 -m zipfile -e files.zip .",
                    "bash boot.sh",
                    "",
                ]
            ),
            {
                "SecretId": NAME,
                "LogGroupName": log_group.log_group_name,
                "Bucket": files.s3_bucket_name,
                "Key": files.s3_object_key,
            },
        )

        image = ec2.MachineImage.latest_amazon_linux2023(cpu_type=ec2.AmazonLinuxCpuType.ARM_64)
        server = ec2.CfnInstance(
            self,
            "Server",
            instance_type="t4g.small",
            image_id=image.get_image(self).image_id,
            iam_instance_profile=profile.ref,
            security_group_ids=[group.attr_group_id],
            user_data=cdk.Fn.base64(user_data),
            block_device_mappings=[
                ec2.CfnInstance.BlockDeviceMappingProperty(
                    device_name="/dev/xvda",
                    ebs=ec2.CfnInstance.EbsProperty(volume_size=20, volume_type="gp3", encrypted=True),
                )
            ],
            tags=[cdk.CfnTag(key="Name", value=NAME)],
        )
        server.node.add_dependency(role)
        server.node.add_dependency(log_group)

        server.override_logical_id(f"Server{files.asset_hash[:10]}")

        distribution = cloudfront.Distribution(
            self,
            "Https",
            comment=NAME,
            price_class=cloudfront.PriceClass.PRICE_CLASS_100,
            default_behavior=cloudfront.BehaviorOptions(
                origin=origins.HttpOrigin(
                    server.attr_public_dns_name,
                    protocol_policy=cloudfront.OriginProtocolPolicy.HTTP_ONLY,
                    read_timeout=cdk.Duration.seconds(60),
                ),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
                allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
                cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
            ),
        )

        cdk.CfnOutput(self, "StoreUrl", value=f"https://{distribution.distribution_domain_name}")
        cdk.CfnOutput(self, "InstanceId", value=server.ref)


app = cdk.App()
StoreStack(
    app,
    "CodiStoreStack",
    stack_name=NAME,
    env=cdk.Environment(region="us-east-1"),
    description="Tienda WooCommerce de prueba para el modulo CoDi Gateway",
)
app.synth()
