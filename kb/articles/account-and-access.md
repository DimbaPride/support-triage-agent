# Account, login and workspace access

## Password reset email not arriving
The reset link is valid for 60 minutes. Check spam and the address on the account. If nothing arrives within 15 minutes, request another link from the login page ("Forgot password"). Corporate mail filters sometimes delay messages from no-reply@brightboard.example; ask the customer's IT to allow-list it. If the customer cannot use email at all, the support team verifies identity manually.
Keywords (pt/es): redefinir senha esqueci a senha restablecer contraseña olvidé contraseña no llega correo e-mail

## Two-factor authentication (2FA) lost device
2FA cannot be disabled by email alone. The support team verifies identity (account email, workspace name, last invoice) and then resets 2FA. Needs agent action.
Keywords (pt/es): 2fa autenticação dois fatores autenticación dos factores perdí el teléfono

## Changing your email address
Go to Settings > Profile > Email, enter the new address and confirm via the link sent to the new address. The old address stops working for login after confirmation.
Keywords (pt/es): mudar email alterar e-mail cambiar correo cambiar email

## Inviting members
Open Members > Invite, enter email addresses and pick a role (Admin, Member, Guest). Guests are free and limited to the boards they are shared on. Invited people get a link that expires after 7 days.
Keywords (pt/es): convidar membro adicionar usuário equipe invitar miembro agregar usuario

## Removing a member and reassigning tasks
Members > the three-dot menu > Deactivate. In the dialog choose a teammate to reassign the leaver's open tasks to. Deactivated members no longer count as billable seats from the next invoice.
Keywords (pt/es): remover membro reatribuir tarefas desativar usuário eliminar miembro reasignar tareas

## Workspace ownership transfer and locked-out owner
An owner can transfer ownership at Settings > Workspace > Transfer ownership. If the owner has left and nobody can act as owner, the support team can transfer ownership after verifying that the request comes from a verified company domain admin. Needs agent action.
Keywords (pt/es): proprietário titularidade transferir propietario transferir propiedad dueño

## Single sign-on (SSO) and SCIM
SAML SSO is available on Business and Enterprise (Settings > Security > Single sign-on). SCIM provisioning with Okta and Azure AD is Enterprise only; setup guide in Help Center > Enterprise > SCIM. If SSO admins are locked out, break-glass owner login with password is available at /login?sso=off for owners.
Keywords (pt/es): sso saml scim okta azure inicio de sesión único

## Deleting an account or workspace
Owners delete a workspace at Settings > Workspace > Delete. Data is retained for 30 days and can be restored by support, then permanently erased. Deleting your personal account is under Settings > Profile > Delete account.
Keywords (pt/es): excluir conta apagar eliminar cuenta borrar cuenta

## Suspected unauthorised access
If a customer suspects unauthorised access: the owner should immediately reset passwords, revoke API tokens (Settings > API > Tokens) and review the audit log (Business and Enterprise: Settings > Security > Audit log). Treat as a security incident; the security team must be involved.
Keywords (pt/es): acesso não autorizado invasão hackeo acceso no autorizado seguridad
