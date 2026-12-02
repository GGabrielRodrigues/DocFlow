import { docflowTypedApi } from "@/lib/api-client"
import type {
  InstitutionDetailResponse,
  UpdateUserRequest,
  UserResponse,
} from "@/lib/api-schema.gen"
import { mapApiInstitution, mapApiUser } from "@/lib/api-session"
import { ApiProblemError } from "@/lib/http-client"
import type {
  CreateUserWithPasswordInput,
  Institution,
  Role,
  User,
} from "@/lib/types"

/** Integração da equipe e dos dados da instituição com a API real (FE-20). */

export const USERS_QUERY_KEY = ["api", "users"] as const
export const INSTITUTION_QUERY_KEY = ["api", "institution"] as const

/** A API aceita no máximo 100 usuários por página (`GET /api/v1/users?page_size=`). */
export const USERS_PAGE_SIZE = 100

export interface InstitutionSettings {
  institution: Institution
  /** Consentimento institucional para processamento por IA em nuvem (RN-15). */
  aiProcessingEnabled: boolean
  /** Se o autor pode aprovar o próprio documento (RN-07). */
  allowAuthorSelfApproval: boolean
}

export interface SavedUser {
  user: User
  existed: boolean
}

export function toApiRole(role: Role): "ADMIN" | "EMPLOYEE" {
  return role === "Administrador da instituição" ? "ADMIN" : "EMPLOYEE"
}

export function toApiUserStatus(status: User["status"]): "ACTIVE" | "INACTIVE" {
  return status === "Ativo" ? "ACTIVE" : "INACTIVE"
}

export function mapApiTeamUser(user: UserResponse): User {
  return mapApiUser(user)
}

export function mapApiInstitutionSettings(
  institution: InstitutionDetailResponse,
): InstitutionSettings {
  return {
    institution: mapApiInstitution(institution),
    aiProcessingEnabled: institution.ai_processing_enabled,
    allowAuthorSelfApproval: institution.allow_author_self_approval,
  }
}

/** Lista toda a equipe da instituição, percorrendo as páginas da API. */
export async function fetchApiUsers(): Promise<User[]> {
  const users: User[] = []
  for (let page = 1; ; page += 1) {
    const response = await docflowTypedApi.users.listUsers({
      page,
      page_size: USERS_PAGE_SIZE,
      sort_by: "name",
      sort_order: "asc",
    })
    users.push(...response.items.map(mapApiTeamUser))
    if (page >= response.total_pages) return users
  }
}

/**
 * Cria (convite por e-mail para definir a senha) ou edita um usuário.
 * Na edição envia só o que mudou; e-mail e senha não são editáveis pela API.
 */
export async function saveApiUser(
  input: CreateUserWithPasswordInput,
  existing?: User,
): Promise<SavedUser> {
  if (!existing) {
    const created = await docflowTypedApi.users.createUser({
      name: input.name.trim(),
      email: input.email.trim(),
      role: toApiRole(input.role),
    })
    return { user: mapApiTeamUser(created), existed: false }
  }

  const changes: UpdateUserRequest = {}
  if (input.name.trim() !== existing.name) changes.name = input.name.trim()
  if (input.role !== existing.role) changes.role = toApiRole(input.role)
  if (input.status !== existing.status) {
    changes.status = toApiUserStatus(input.status)
  }
  if (Object.keys(changes).length === 0) {
    return { user: existing, existed: true }
  }
  const updated = await docflowTypedApi.users.updateUser(existing.id, changes)
  return { user: mapApiTeamUser(updated), existed: true }
}

export async function fetchApiInstitutionSettings(): Promise<InstitutionSettings> {
  return mapApiInstitutionSettings(
    await docflowTypedApi.identity.getInstitution(),
  )
}

/** Atualiza só os dados cadastrais editáveis; CNPJ e tipo são imutáveis na API. */
export async function updateApiInstitution(
  updated: Institution,
): Promise<InstitutionSettings> {
  return mapApiInstitutionSettings(
    await docflowTypedApi.identity.updateInstitution({
      name: updated.name.trim(),
      email: updated.email.trim(),
      phone: updated.phone.trim() || null,
      address: updated.address.trim() || null,
    }),
  )
}

export async function updateApiDocumentApprovalPolicy(
  allowAuthorSelfApproval: boolean,
): Promise<boolean> {
  const response = await docflowTypedApi.identity.updateDocumentApprovalPolicy({
    allow_author_self_approval: allowAuthorSelfApproval,
  })
  return response.allow_author_self_approval
}

export async function updateApiAiProcessingConsent(
  enabled: boolean,
): Promise<boolean> {
  const response = await docflowTypedApi.identity.updateAiProcessingConsent({
    enabled,
  })
  return response.enabled
}

/** Mensagem do backend para exibir ao usuário, com o `request_id` para suporte. */
export function describeApiError(error: unknown): string {
  if (error instanceof ApiProblemError) {
    const message = error.detail || error.title || error.message
    return error.requestId ? `${message} (código: ${error.requestId})` : message
  }
  if (error instanceof Error && error.message) return error.message
  return "Não foi possível concluir a operação."
}
