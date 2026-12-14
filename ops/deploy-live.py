"""Punto de entrada de CDK para actualizar el stack que ya está desplegado.

El stack vivo tiene nombres fijos (secretos, funciones y grupos de logs) que el código del repositorio no declara.
Desplegar sin ellos reemplazaría las Lambdas y los secretos. Este archivo los reproduce sin cambiar el stack.
Lo usa ops/deploy-live.ps1.
"""

import sys
import types
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import aws_lambda as lam
from aws_cdk import aws_logs as logs
import importlib
import os
from aws_cdk import aws_secretsmanager as sm

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "infra"))
mod = importlib.import_module("stacks.wordpress_stack")
name = "codi-gateway-woo"
suffix = {"PeyApiKeySecret": "pey-api", "PeyWebhookSecret": "pey-webhook"}


class Overlay(types.SimpleNamespace):
    """Un módulo de CDK con algunos constructores sustituidos."""

    def __init__(self, base, **overrides):
        super().__init__(**overrides)
        self._base = base

    def __getattr__(self, attr):
        return getattr(self._base, attr)


mod.secretsmanager = Overlay(sm, Secret=lambda s, i, **k: sm.Secret(s, i, secret_name=f"{name}-{suffix[i]}", **k))
mod._lambda = Overlay(lam, Function=lambda s, i, **k: lam.Function(s, i, function_name=f"{name}-{i}", **k))
mod.logs = Overlay(
    logs,
    LogGroup=lambda s, i, **k: logs.LogGroup(s, i, log_group_name=f"/aws/lambda/{name}-{i.removesuffix('Logs')}", **k),
)

app = cdk.App()
mod.CodiWpStack(
    app,
    "CodiWpStack",
    alarm_email=None,
    stack_name=name,
    env=cdk.Environment(account=os.environ.get("CDK_DEFAULT_ACCOUNT"), region=os.environ.get("CDK_DEFAULT_REGION")),
    description="CoDi Gateway para WordPress/WooCommerce (API de cobros CoDi con Pey)",
)
app.synth()
