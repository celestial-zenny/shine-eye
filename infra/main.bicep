// ShineEye on Azure: Container Apps (bot and hunter always on, dashboard optional), Blob and
// Files storage, secrets, Log Analytics for logs, and a registry for the images.
//
// Deploy in two passes (see docs/azure.md):
//   1. deployApps=false  creates the platform; then put the secrets into Key Vault.
//   2. deployApps=true   adds the bot and hunter apps (and the dashboard with
//                        deployDashboard=true), which read those secrets.
//
// How much the deploying account may do decides `accessMode` (docs/azure.md, "Limited rights"):
//   keyVaultRbac      (default) Key Vault with Azure RBAC; the apps' managed identity gets the
//                     Key Vault Secrets User and AcrPull roles. Needs Owner, or Contributor plus
//                     User Access Administrator, because it creates role assignments.
//   keyVaultPolicies  Key Vault with access policies instead of roles, and the registry's admin
//                     login instead of AcrPull. Works with plain Contributor on the resource group.
//   appSecrets        No Key Vault: secret values are passed as secure parameters at deploy time
//                     and kept as Container App secrets. For when Key Vault can't be created.
// No secret is ever written in this file or in a committed parameter file.

targetScope = 'resourceGroup'

@description('Azure region for every resource.')
param location string = resourceGroup().location

@description('Short lowercase prefix used to build default resource names.')
@minLength(3)
@maxLength(11)
param prefix string = 'shineeye'

@description('Suffix that keeps globally unique names (storage, registry, Key Vault) unique.')
param suffix string = uniqueString(resourceGroup().id)

param logAnalyticsName string = '${prefix}-logs'
param identityName string = '${prefix}-identity'
param storageAccountName string = toLower(take('${prefix}${suffix}', 24))
param fileShareName string = 'shineeye-data'
param evidenceContainerName string = 'evidence'
param keyVaultName string = toLower(take('${prefix}-kv-${suffix}', 24))
param registryName string = toLower(take('${prefix}acr${suffix}', 50))
param environmentName string = '${prefix}-env'
param botAppName string = '${prefix}-bot'
param hunterAppName string = '${prefix}-hunter'
param dashboardAppName string = '${prefix}-dashboard'
param ocrAccountName string = toLower(take('${prefix}-ocr-${suffix}', 64))
param speechAccountName string = toLower(take('${prefix}-speech-${suffix}', 64))
param scannerAppName string = '${prefix}-scanner'
param scannerIdentityName string = '${prefix}-scanner-identity'

@description('Where the apps get their secrets; see the header comment.')
@allowed(['keyVaultRbac', 'keyVaultPolicies', 'appSecrets'])
param accessMode string = 'keyVaultRbac'

@description('keyVaultPolicies only: object id of the person who sets the secrets (az ad signed-in-user show --query id -o tsv).')
param keyVaultAdminObjectId string = ''

@description('Days to keep logs. Logs hold no phone numbers or message text, only operational events.')
@minValue(30)
@maxValue(730)
param logRetentionDays int = 30

@description('Second pass: create the bot and hunter apps. Needs the image and the secrets in place.')
param deployApps bool = false

@description('With deployApps: also run the public dashboard as a Container App.')
param deployDashboard bool = false

@description('Read the text in screenshots people forward to the bot (Azure AI Document Intelligence, Read model). On by default since Microsoft.CognitiveServices was registered on the hackathon subscription (21 Dec 2026); set false to turn it off. With useKeyVault the bot reads the key and endpoint from Key Vault secrets shineeye-ocr-key and shineeye-ocr-endpoint.')
param enableOcr bool = true

@description('Document Intelligence tier: F0 is free (500 pages a month, one F0 per subscription, images up to 4 MB); S0 costs about $1.50 per 1,000 pages.')
@allowed(['F0', 'S0'])
param ocrSku string = 'F0'

@description('Transcribe voice notes people send to the bot (Azure AI Speech, LLM Speech: en, ha, yo, ig). Needs a region where LLM Speech is available.')
param enableTranscription bool = false

@description('Speech tier: F0 is free (one per subscription, a few audio hours a month); S0 is pay as you go. Check that LLM Speech is offered on the chosen tier and region.')
@allowed(['F0', 'S0'])
param speechSku string = 'F0'

@description('Let the bot open forwarded links (page scans) and re-read INEC\'s press page. Off: the bot answers from the address score, the text rules, the official list and the saved INEC statements, and opens nothing (the setting for judging and election week).')
param liveFetch bool = false

@description('Messages the bot works on at once; over this each new message gets a short "busy" text reply (SHINEEYE_BOT_MAX_QUEUE).')
@minValue(1)
param botMaxQueue int = 200

@description('One line added under every bot reply in election week, e.g. a portal closure INEC announced (SHINEEYE_NOTICE). Empty: none.')
@maxLength(300)
param botNotice string = ''

@description('Run page scans in a separate Container App with no secrets (internal ingress only). Needs a registry login that can only pull: accessMode keyVaultRbac, or images from another registry (backendImage).')
param separateScanner bool = false

@description('Create an Azure Container Registry. Set false when every image comes from another registry.')
param createRegistry bool = true

@description('Backend image tag in the Azure registry, e.g. a git commit hash. Used when backendImage is empty.')
param imageTag string = ''

@description('Backend image name inside the Azure registry.')
param imageRepository string = 'shineeye'

@description('Dashboard image name inside the Azure registry.')
param dashboardRepository string = 'shineeye-dashboard'

@description('Full backend image reference from another registry, e.g. ghcr.io/OWNER/REPO/backend:SHA. Overrides the Azure registry image.')
param backendImage string = ''

@description('Full dashboard image reference from another registry. Overrides the Azure registry image.')
param dashboardImage string = ''

@description('Login server of that other registry when it is private, e.g. ghcr.io. Empty for a public image.')
param externalRegistryServer string = ''

@description('User name for the other registry, e.g. the GitHub account that owns the package.')
param externalRegistryUsername string = ''

@description('Password or token for the other registry (for GHCR: a token with read:packages). Never commit it.')
@secure()
param externalRegistryPassword string = ''

@description('Self-hosted Certificate Transparency feed run next to the hunter (public data only).')
param certstreamImage string = 'docker.io/0rickyy0/certstream-server-go@sha256:67d6cfe61aeb4a0c1e9e892c42dc2a8d22f4cdd9367a49199fe0cdf69e84d528' // :latest on 21 Dec 2026, pinned

@description('Mirror flagged domains, scans and takedowns to the Supabase dashboard from the hunter.')
param enableSupabaseSync bool = true

@description('Sign evidence-ledger checkpoints from the hunter (Key Vault secret shineeye-ledger-signing-key, or ledgerSigningKey when useKeyVault is false). Off: the ledger is still kept, but unsigned.')
param signLedger bool = false

@description('Base64 Ed25519 private key for ledger checkpoints, only when useKeyVault is false. Never commit it.')
@secure()
param ledgerSigningKey string = ''

@description('Answer on Telegram as well as WhatsApp (POST /telegram on the bot). Key Vault secrets shineeye-telegram-bot-token and shineeye-telegram-webhook-secret, or the two parameters below when useKeyVault is false. Off: no Telegram.')
param enableTelegram bool = false

@description('Telegram bot token from @BotFather, only when useKeyVault is false. Never commit it.')
@secure()
param telegramBotToken string = ''

@description('Secret Telegram sends with every update (16 to 256 of A-Z a-z 0-9 _ -), only when useKeyVault is false.')
@secure()
param telegramWebhookSecret string = ''

@description('The Telegram bot username (without @) for the dashboard button. Empty: no Telegram button.')
param telegramUsername string = ''

@description('Seconds between syncs to Supabase when enableSupabaseSync is true.')
@minValue(60)
param syncEverySeconds int = 600

@description('Graph API version for the WhatsApp Cloud API.')
param whatsappApiVersion string = 'v21.0'

@description('Bot reply mode. Keep voice+text: voice notes are a core feature.')
@allowed(['voice+text', 'voice', 'text'])
param botReplyMode string = 'voice+text'

@description('Dashboard: the bot\'s WhatsApp number in international format, digits only. Empty hides the "Check a link on WhatsApp" button.')
param whatsappNumber string = ''

@description('Public https address of the dashboard that search engines should index (canonical links, sitemap). Set it to the one address you share, e.g. the dashboard Container App URL after the first deploy. Empty: no canonical links.')
param dashboardSiteUrl string = ''

@description('CPU cores and memory for the bot. Allowed Consumption pairs: 0.5/1Gi, 0.75/1.5Gi, 1.0/2Gi ...')
param botCpu string = '0.5'
param botMemory string = '1Gi'

@description('CPU and memory for the hunter container. Hunter plus feed must add up to an allowed pair.')
// The public CT logs send about 3,500 certificates a second. On 0.25 vCPU the hunter fell behind and
// the feed skipped hundreds of thousands of certificates for it ("client can't keep up").
param hunterCpu string = '0.75'
param hunterMemory string = '1.5Gi'
// The feed reads every public CT log. On 0.25 vCPU it fell behind within minutes (growing queue,
// DNS and HTTP timeouts, then the hunter's websocket handshake timed out), so it gets 0.75.
param certstreamCpu string = '0.75'
param certstreamMemory string = '1.5Gi'

@description('CPU and memory for the dashboard.')
param dashboardCpu string = '0.25'
param scannerCpu string = '0.5'
param scannerMemory string = '1Gi'
param dashboardMemory string = '0.5Gi'

// appSecrets only. Pass them at deploy time (docs/azure.md); they become Container App secrets.
@secure()
param whatsappAccessToken string = ''
@secure()
param whatsappPhoneNumberId string = ''
@secure()
param whatsappAppSecret string = ''
@secure()
param whatsappVerifyToken string = ''
@secure()
param hashSalt string = ''
@secure()
param supabaseUrl string = ''
@secure()
param supabaseServiceRoleKey string = ''
@secure()
param supabaseAnonKey string = ''

var tags = {
  project: 'shineeye'
}

var useKeyVault = accessMode != 'appSecrets'
var useRoles = accessMode == 'keyVaultRbac'
var useAcrBackend = empty(backendImage)
var useAcrDashboard = empty(dashboardImage)
var needsAcr = deployApps && (useAcrBackend || (deployDashboard && useAcrDashboard))
// The registry's admin login is only used when roles can't be assigned.
var acrAdmin = createRegistry && !useRoles
// Built from names, not from the vault resource, so it also compiles when no vault is created.
// The scanner opens suspect pages, so it gets no secret that could do harm. ACR's admin password
// can push images, so with it (keyVaultPolicies/appSecrets) the bot keeps scanning in-process.
var scannerPullOnly = !useAcrBackend || useRoles
var deployScanner = deployApps && separateScanner && scannerPullOnly
var scannerOwnIdentity = deployScanner && useAcrBackend
var vaultUri = 'https://${keyVaultName}${az.environment().suffixes.keyvaultDns}/'

// Built-in role definition ids.
var roles = {
  acrPull: '7f951dda-4ed3-4680-a7ca-43fe172d538d'
  keyVaultSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
}

// Key Vault secret names. Values are set by hand with `az keyvault secret set` (docs/azure.md).
var botSecretNames = [
  'whatsapp-access-token'
  'whatsapp-phone-number-id'
  'whatsapp-app-secret'
  'whatsapp-verify-token'
  'shineeye-hash-salt'
]
var syncSecretNames = [
  'supabase-url'
  'supabase-service-role-key'
]
var dashboardSecretNames = [
  'supabase-url'
  'supabase-anon-key'
]

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logAnalyticsName
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: logRetentionDays
  }
}

// Lets the apps read Key Vault (and pull from the registry with roles) without any stored password.
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = if (useKeyVault) {
  name: identityName
  location: location
  tags: tags
}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageAccountName
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    accessTier: 'Hot'
    allowBlobPublicAccess: false
    // Container Apps mounts Azure Files with the account key, so shared key access stays on.
    allowSharedKeyAccess: true
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
}

resource fileService 'Microsoft.Storage/storageAccounts/fileServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

// Working files: SQLite databases, screenshots, packs, model cache. Mounted at /data.
resource share 'Microsoft.Storage/storageAccounts/fileServices/shares@2023-05-01' = {
  parent: fileService
  name: fileShareName
  properties: {
    shareQuota: 20
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
  properties: {
    deleteRetentionPolicy: {
      enabled: true
      days: 7
    }
  }
}

// Screenshots and evidence pack PDFs. Private: nothing is publicly listable. Not written to yet
// (evidence still goes to Supabase Storage); grant the identity Storage Blob Data Contributor on
// this account when sync starts uploading here, not before.
resource evidence 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: evidenceContainerName
  properties: {
    publicAccess: 'None'
  }
}

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = if (useKeyVault) {
  name: keyVaultName
  location: location
  tags: tags
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: useRoles
    // Access policies (keyVaultPolicies): the apps may only read secrets; the named person may
    // also set and delete them. Ignored when RBAC is on.
    accessPolicies: useRoles ? [] : concat([
      {
        tenantId: subscription().tenantId
        objectId: identity!.properties.principalId
        permissions: {
          secrets: ['get', 'list']
        }
      }
    ], empty(keyVaultAdminObjectId) ? [] : [
      {
        tenantId: subscription().tenantId
        objectId: keyVaultAdminObjectId
        permissions: {
          secrets: ['get', 'list', 'set', 'delete']
        }
      }
    ])
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    publicNetworkAccess: 'Enabled'
  }
}

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' = if (createRegistry) {
  name: registryName
  location: location
  tags: tags
  sku: {
    name: 'Basic'
  }
  properties: {
    adminUserEnabled: acrAdmin
  }
}

// Reads screenshots for the bot. The bot asks it to delete each picture right after reading
// (Delete Analyze Result) instead of the default 24 hours.
resource ocr 'Microsoft.CognitiveServices/accounts@2024-10-01' = if (enableOcr) {
  name: ocrAccountName
  location: location
  tags: tags
  kind: 'FormRecognizer'
  sku: {
    name: ocrSku
  }
  properties: {
    customSubDomainName: ocrAccountName
    publicNetworkAccess: 'Enabled'
  }
}

// Transcribes voice notes for the bot. Audio is sent per request and kept in memory only by the bot.
resource speech 'Microsoft.CognitiveServices/accounts@2024-10-01' = if (enableTranscription) {
  name: speechAccountName
  location: location
  tags: tags
  kind: 'SpeechServices'
  sku: {
    name: speechSku
  }
  properties: {
    customSubDomainName: speechAccountName
    publicNetworkAccess: 'Enabled'
  }
}

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (useRoles && createRegistry) {
  name: guid(registryName, identityName, roles.acrPull)
  scope: registry
  properties: {
    principalId: identity!.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.acrPull)
  }
}

resource secretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (useRoles) {
  name: guid(keyVaultName, identityName, roles.keyVaultSecretsUser)
  scope: vault
  properties: {
    principalId: identity!.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultSecretsUser)
  }
}

// The scanner's own identity may only pull images: no Key Vault role, unlike the shared identity.
resource scannerIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = if (scannerOwnIdentity) {
  name: scannerIdentityName
  location: location
  tags: tags
}

resource scannerAcrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (useRoles && scannerOwnIdentity && createRegistry) {
  name: guid(registryName, scannerIdentityName, roles.acrPull)
  scope: registry
  properties: {
    principalId: scannerIdentity!.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.acrPull)
  }
}

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: environmentName
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

resource environmentShare 'Microsoft.App/managedEnvironments/storages@2024-03-01' = {
  parent: environment
  name: fileShareName
  properties: {
    azureFile: {
      accountName: storage.name
      accountKey: storage.listKeys().keys[0].value
      shareName: share.name
      accessMode: 'ReadWrite'
    }
  }
}

var acrServer = createRegistry ? registry!.properties.loginServer : ''
var botImage = useAcrBackend ? '${acrServer}/${imageRepository}:${imageTag}' : backendImage
var webImage = useAcrDashboard ? '${acrServer}/${dashboardRepository}:${imageTag}' : dashboardImage

// How each app logs in to its registry. With roles: the managed identity (AcrPull). Without:
// the registry's admin password, kept as a Container App secret. Another private registry
// (e.g. GHCR): the user name and token given as parameters. A public image needs nothing.
var acrLogin = useRoles ? {
  server: acrServer
  identity: identity.id
} : {
  server: acrServer
  username: acrAdmin ? registry!.listCredentials().username : ''
  passwordSecretRef: 'acr-password'
}
var externalLogin = {
  server: externalRegistryServer
  username: externalRegistryUsername
  passwordSecretRef: 'registry-password'
}
var acrSecret = (needsAcr && !useRoles && acrAdmin) ? [
  {
    name: 'acr-password'
    value: registry!.listCredentials().passwords[0].value
  }
] : []
var externalSecret = empty(externalRegistryServer) ? [] : [
  {
    name: 'registry-password'
    value: externalRegistryPassword
  }
]
var backendRegistries = useAcrBackend ? [acrLogin] : (empty(externalRegistryServer) ? [] : [externalLogin])
var backendRegistrySecrets = useAcrBackend ? acrSecret : externalSecret
var dashboardRegistries = useAcrDashboard ? [acrLogin] : (empty(externalRegistryServer) ? [] : [externalLogin])
var dashboardRegistrySecrets = useAcrDashboard ? acrSecret : externalSecret

// Secret references (Key Vault) or values (appSecrets) for each app.
var botSecretsFromVault = [for name in botSecretNames: {
  name: name
  keyVaultUrl: '${vaultUri}secrets/${name}'
  identity: useKeyVault ? identity.id : ''
}]
var botSecretsInline = [
  { name: 'whatsapp-access-token', value: whatsappAccessToken }
  { name: 'whatsapp-phone-number-id', value: whatsappPhoneNumberId }
  { name: 'whatsapp-app-secret', value: whatsappAppSecret }
  { name: 'whatsapp-verify-token', value: whatsappVerifyToken }
  { name: 'shineeye-hash-salt', value: hashSalt }
]
var syncSecretsFromVault = [for name in syncSecretNames: {
  name: name
  keyVaultUrl: '${vaultUri}secrets/${name}'
  identity: useKeyVault ? identity.id : ''
}]
var syncSecretsInline = [
  { name: 'supabase-url', value: supabaseUrl }
  { name: 'supabase-service-role-key', value: supabaseServiceRoleKey }
]
var dashboardSecretsFromVault = [for name in dashboardSecretNames: {
  name: name
  keyVaultUrl: '${vaultUri}secrets/${name}'
  identity: useKeyVault ? identity.id : ''
}]
var dashboardSecretsInline = [
  { name: 'supabase-url', value: supabaseUrl }
  { name: 'supabase-anon-key', value: supabaseAnonKey }
]
var botSecrets = useKeyVault ? botSecretsFromVault : botSecretsInline
var ledgerSecrets = signLedger ? (useKeyVault ? [
  {
    name: 'shineeye-ledger-signing-key'
    keyVaultUrl: '${vaultUri}secrets/shineeye-ledger-signing-key'
    identity: identity.id
  }
] : [
  { name: 'shineeye-ledger-signing-key', value: ledgerSigningKey }
]) : []
var telegramSecrets = enableTelegram ? (useKeyVault ? [
  {
    name: 'shineeye-telegram-bot-token'
    keyVaultUrl: '${vaultUri}secrets/shineeye-telegram-bot-token'
    identity: identity.id
  }
  {
    name: 'shineeye-telegram-webhook-secret'
    keyVaultUrl: '${vaultUri}secrets/shineeye-telegram-webhook-secret'
    identity: identity.id
  }
] : [
  { name: 'shineeye-telegram-bot-token', value: telegramBotToken }
  { name: 'shineeye-telegram-webhook-secret', value: telegramWebhookSecret }
]) : []
var botTelegramEnv = enableTelegram ? [
  { name: 'TELEGRAM_BOT_TOKEN', secretRef: 'shineeye-telegram-bot-token' }
  { name: 'TELEGRAM_WEBHOOK_SECRET', secretRef: 'shineeye-telegram-webhook-secret' }
] : []
var syncSecrets = enableSupabaseSync ? (useKeyVault ? syncSecretsFromVault : syncSecretsInline) : []
var dashboardSecrets = useKeyVault ? dashboardSecretsFromVault : dashboardSecretsInline

// With a vault, the apps carry the managed identity; without one they need none.
var appIdentity = useKeyVault ? {
  type: 'UserAssigned'
  userAssignedIdentities: {
    '${identity.id}': {}
  }
} : {
  type: 'None'
}

var dataVolume = {
  name: 'data'
  storageType: 'AzureFile'
  storageName: environmentShare.name
  // The image runs as uid 10001; SMB mounts otherwise belong to root.
  // nobrl: SQLite's byte-range locks fail on SMB ("database is locked"). Each database file has one
  // writer (one replica per app), so local locks are enough.
  mountOptions: 'uid=10001,gid=10001,dir_mode=0750,file_mode=0640,nobrl'
}
var dataMount = [
  {
    volumeName: 'data'
    mountPath: '/data'
  }
]

// The OCR key and endpoint: from Key Vault (shineeye-ocr-key, shineeye-ocr-endpoint, stored there
// once from the account, see docs/HANDOVER.md) or, without Key Vault, straight from the account.
// Never typed in and never a literal.
var botOcrSecrets = enableOcr ? (useKeyVault ? [
  {
    name: 'ocr-key'
    keyVaultUrl: '${vaultUri}secrets/shineeye-ocr-key'
    identity: identity.id
  }
  {
    name: 'ocr-endpoint'
    keyVaultUrl: '${vaultUri}secrets/shineeye-ocr-endpoint'
    identity: identity.id
  }
] : [
  { name: 'ocr-key', value: ocr!.listKeys().key1 }
  { name: 'ocr-endpoint', value: ocr!.properties.endpoint }
]) : []
var botOcrEnv = enableOcr ? [
  { name: 'AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT', secretRef: 'ocr-endpoint' }
  { name: 'AZURE_DOCUMENT_INTELLIGENCE_KEY', secretRef: 'ocr-key' }
] : []

// Same for the Speech key.
var botSpeechSecrets = enableTranscription ? [
  { name: 'speech-key', value: speech!.listKeys().key1 }
] : []
var botSpeechEnv = enableTranscription ? [
  { name: 'AZURE_SPEECH_ENDPOINT', value: speech!.properties.endpoint }
  { name: 'AZURE_SPEECH_KEY', secretRef: 'speech-key' }
] : []

// Page scans apart from the bot: no secrets, no Key Vault, no data volume, reachable only from
// inside the environment. A page that escaped the browser would find nothing worth stealing.
resource scanner 'Microsoft.App/containerApps@2024-03-01' = if (deployScanner) {
  name: scannerAppName
  location: location
  tags: tags
  identity: scannerOwnIdentity ? {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${scannerIdentity.id}': {}
    }
  } : {
    type: 'None'
  }
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: false
        targetPort: 8000
        transport: 'auto'
        allowInsecure: false
      }
      registries: useAcrBackend ? [
        {
          server: acrServer
          identity: scannerOwnIdentity ? scannerIdentity.id : ''
        }
      ] : (empty(externalRegistryServer) ? [] : [externalLogin])
      secrets: useAcrBackend ? [] : externalSecret
    }
    template: {
      containers: [
        {
          name: 'scanner'
          image: botImage
          args: ['scanner']
          resources: {
            cpu: json(scannerCpu)
            memory: scannerMemory
          }
          env: [
            { name: 'PORT', value: '8000' }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: '/health'
                port: 8000
              }
              initialDelaySeconds: 10
              periodSeconds: 30
            }
          ]
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
    }
  }
  dependsOn: [scannerAcrPull]
}

var scannerInternalUrl = deployScanner ? 'https://${scanner!.properties.configuration.ingress.fqdn}' : ''
var botScannerEnv = deployScanner ? [
  { name: 'SHINEEYE_SCANNER_URL', value: scannerInternalUrl }
] : []

resource bot 'Microsoft.App/containerApps@2024-03-01' = if (deployApps) {
  name: botAppName
  location: location
  tags: tags
  identity: appIdentity
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8000
        transport: 'auto'
        allowInsecure: false
      }
      registries: backendRegistries
      secrets: concat(botSecrets, backendRegistrySecrets, botOcrSecrets, botSpeechSecrets, telegramSecrets)
    }
    template: {
      containers: [
        {
          name: 'bot'
          image: botImage
          args: ['bot']
          resources: {
            cpu: json(botCpu)
            memory: botMemory
          }
          env: concat([
            { name: 'WHATSAPP_ACCESS_TOKEN', secretRef: 'whatsapp-access-token' }
            { name: 'WHATSAPP_PHONE_NUMBER_ID', secretRef: 'whatsapp-phone-number-id' }
            { name: 'WHATSAPP_APP_SECRET', secretRef: 'whatsapp-app-secret' }
            { name: 'WHATSAPP_VERIFY_TOKEN', secretRef: 'whatsapp-verify-token' }
            { name: 'SHINEEYE_HASH_SALT', secretRef: 'shineeye-hash-salt' }
            { name: 'WHATSAPP_API_VERSION', value: whatsappApiVersion }
            { name: 'SHINEEYE_BOT_REPLY', value: botReplyMode }
            { name: 'SHINEEYE_LIVE_FETCH', value: liveFetch ? '1' : '0' }
            { name: 'SHINEEYE_BOT_MAX_QUEUE', value: string(botMaxQueue) }
            { name: 'SHINEEYE_NOTICE', value: botNotice }
            { name: 'PORT', value: '8000' }
          ], botOcrEnv, botSpeechEnv, botScannerEnv, botTelegramEnv)
          volumeMounts: dataMount
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: '/health'
                port: 8000
              }
              initialDelaySeconds: 10
              periodSeconds: 30
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/health'
                port: 8000
              }
              periodSeconds: 10
            }
          ]
        }
      ]
      // Exactly one replica: rate limits and duplicate-message tracking are kept in memory.
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
      volumes: [dataVolume]
    }
  }
  dependsOn: [acrPull, secretsUser, vault]
}

var hunterSyncEnv = enableSupabaseSync ? [
  { name: 'SUPABASE_URL', secretRef: 'supabase-url' }
  { name: 'SUPABASE_SERVICE_ROLE_KEY', secretRef: 'supabase-service-role-key' }
  { name: 'SHINEEYE_SYNC_EVERY', value: string(syncEverySeconds) }
] : []
var hunterLedgerEnv = signLedger ? [
  { name: 'SHINEEYE_LEDGER_SIGNING_KEY', secretRef: 'shineeye-ledger-signing-key' }
] : []

// Always-on background service (no ingress): Container Apps jobs are for tasks that finish.
resource hunter 'Microsoft.App/containerApps@2024-03-01' = if (deployApps) {
  name: hunterAppName
  location: location
  tags: tags
  identity: appIdentity
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      registries: backendRegistries
      secrets: concat(syncSecrets, ledgerSecrets, backendRegistrySecrets)
    }
    template: {
      containers: [
        {
          name: 'hunter'
          image: botImage
          args: ['hunter']
          resources: {
            cpu: json(hunterCpu)
            memory: hunterMemory
          }
          env: concat([
            // The feed runs as a sidecar in the same app, reachable on localhost.
            { name: 'CERTSTREAM_URL', value: 'ws://localhost:8080/domains-only' }
          ], hunterSyncEnv, hunterLedgerEnv)
          volumeMounts: dataMount
        }
        {
          name: 'certstream'
          image: certstreamImage
          resources: {
            cpu: json(certstreamCpu)
            memory: certstreamMemory
          }
          env: [
            // Match Go's thread count to the CPU share, so the runtime isn't throttled in bursts.
            { name: 'GOMAXPROCS', value: '1' }
          ]
        }
      ]
      // One hunter: two would write the same SQLite file.
      scale: {
        minReplicas: 1
        maxReplicas: 1
      }
      volumes: [dataVolume]
    }
  }
  dependsOn: [acrPull, secretsUser, vault]
}

// Public, read-only dashboard (Next.js standalone server). It only reads Supabase with the anon
// key, server-side; it has no access to the bot, the hunter's files or any other secret.
resource dashboard 'Microsoft.App/containerApps@2024-03-01' = if (deployApps && deployDashboard) {
  name: dashboardAppName
  location: location
  tags: tags
  identity: appIdentity
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 3000
        transport: 'auto'
        allowInsecure: false
      }
      registries: dashboardRegistries
      secrets: concat(dashboardSecrets, dashboardRegistrySecrets)
    }
    template: {
      containers: [
        {
          name: 'dashboard'
          image: webImage
          resources: {
            cpu: json(dashboardCpu)
            memory: dashboardMemory
          }
          env: [
            { name: 'SUPABASE_URL', secretRef: 'supabase-url' }
            { name: 'SUPABASE_ANON_KEY', secretRef: 'supabase-anon-key' }
            { name: 'SHINEEYE_WHATSAPP_NUMBER', value: whatsappNumber }
            { name: 'SHINEEYE_TELEGRAM_USERNAME', value: telegramUsername }
            { name: 'SHINEEYE_SITE_URL', value: dashboardSiteUrl }
            { name: 'PORT', value: '3000' }
            { name: 'HOSTNAME', value: '0.0.0.0' }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: '/'
                port: 3000
              }
              initialDelaySeconds: 15
              periodSeconds: 60
            }
          ]
        }
      ]
      // Always one copy, so a judge never waits for a cold start; it is stateless, so this can grow.
      scale: {
        minReplicas: 1
        maxReplicas: 2
      }
    }
  }
  dependsOn: [acrPull, secretsUser, vault]
}

output registryLoginServer string = acrServer
output registryName string = createRegistry ? registry!.name : ''
output keyVaultName string = useKeyVault ? vault!.name : ''
output storageAccountName string = storage.name
output evidenceContainer string = evidence.name
output environmentName string = environment.name
output botUrl string = deployApps ? 'https://${bot!.properties.configuration.ingress.fqdn}' : ''
output webhookUrl string = deployApps ? 'https://${bot!.properties.configuration.ingress.fqdn}/webhook' : ''
output ocrEndpoint string = enableOcr ? ocr!.properties.endpoint : ''
output speechEndpoint string = enableTranscription ? speech!.properties.endpoint : ''
output dashboardUrl string = (deployApps && deployDashboard) ? 'https://${dashboard!.properties.configuration.ingress.fqdn}' : ''
output scannerUrl string = scannerInternalUrl
