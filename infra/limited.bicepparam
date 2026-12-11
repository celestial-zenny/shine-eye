// Parameters for an account that can't create role assignments (e.g. Contributor on a resource
// group given by the hackathon). See docs/azure.md, "Limited rights". Names and settings only:
// secrets go into Key Vault with `az keyvault secret set`, never into this file.
using 'main.bicep'

param prefix = 'shineeye'
// Key Vault access policies and the registry's admin login instead of Azure role assignments.
param accessMode = 'keyVaultPolicies'
// Your own object id, so you may set the secrets: az ad signed-in-user show --query id -o tsv
param keyVaultAdminObjectId = ''
param deployApps = false
param deployDashboard = true
param imageTag = ''
param enableSupabaseSync = true
param syncEverySeconds = 600
