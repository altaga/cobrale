#!/usr/bin/env python3
"""CoDi Gateway para WooCommerce — punto de entrada de AWS CDK.

Parámetros (contexto de CDK, sin valores fijos en el código):

    cdk deploy -c stack_name=mi-tienda -c alarm_email=ops@ejemplo.com

La región y la cuenta vienen del entorno (CDK_DEFAULT_REGION / CDK_DEFAULT_ACCOUNT)
o de la configuración de AWS CLI del operador.
"""

import os
from pathlib import Path

import aws_cdk as cdk

from stacks.wordpress_stack import CodiWpStack

app = cdk.App()

stack_name = app.node.try_get_context("stack_name") or "codi-gateway-woo"
alarm_email = app.node.try_get_context("alarm_email") or None

CodiWpStack(
    app,
    "CodiWpStack",
    alarm_email=alarm_email,
    stack_name=stack_name,
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=os.environ.get("CDK_DEFAULT_REGION"),
    ),
    description="CoDi Gateway para WordPress/WooCommerce (API de cobros CoDi con Pey)",
)

# La demo pública vive en demo-prod/ y no es parte del plugin: solo se despliega si está.
if (Path(__file__).resolve().parents[1] / "demo-prod" / "web").is_dir():
    from stacks.demo_stack import CodiWpDemoStack

    CodiWpDemoStack(
        app,
        "CodiWpDemoStack",
        stack_name="codi-gateway-woo-web",
        env=cdk.Environment(region="us-east-1"),
        description="CoDi Gateway WooCommerce: demo publica (Next.js en Lambda + API Gateway)",
    )

app.synth()
