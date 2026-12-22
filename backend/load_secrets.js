const { InfisicalSDK } = require('@infisical/sdk');

// Logs in with the ECS task role, so there is no Infisical token to store
async function loadSecrets() {
    const client = new InfisicalSDK({ siteUrl: 'https://app.infisical.com' });
    await client.auth().awsIamAuth.login({ identityId: process.env.INFISICAL_IDENTITY_ID });

    const { secrets } = await client.secrets().listSecrets({
        environment: 'prod',
        projectId: process.env.INFISICAL_PROJECT_ID,
        secretPath: '/',
        viewSecretValue: true,
    });

    for (const { secretKey, secretValue } of secrets) {
        process.env[secretKey] = secretValue;
    }
    console.log(`Loaded ${secrets.length} secrets from Infisical`);
}

module.exports = loadSecrets;
