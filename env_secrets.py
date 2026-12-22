import os

from infisical_sdk import InfisicalSDKClient


def load_secrets():
    """Copy the prod secrets from Infisical into the environment.

    Logs in with the ECS task role, so there is no Infisical token to store.
    """
    client = InfisicalSDKClient(host="https://app.infisical.com")
    client.auth.aws_auth.login(identity_id=os.environ["INFISICAL_IDENTITY_ID"])

    response = client.secrets.list_secrets(
        project_id=os.environ["INFISICAL_PROJECT_ID"],
        environment_slug="prod",
        secret_path="/",
        view_secret_value=True,
    )
    for secret in response.secrets:
        os.environ[secret.secretKey] = secret.secretValue

    print(f"Loaded {len(response.secrets)} secrets from Infisical")
