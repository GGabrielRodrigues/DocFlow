import { useEffect, useMemo, useRef } from "react"

import {
  type QueryKey,
  type UseQueryResult,
  useMutation,
  useQuery,
  useQueryClient,
} from "@/lib/query"

import type {
  CreateUserWithPasswordInput,
  Institution,
  User,
} from "@/lib/types"

import { InstitutionPage } from "./InstitutionPage"

import { UsersPage } from "./UsersPage"

import {
  INSTITUTION_QUERY_KEY,
  type InstitutionSettings,
  USERS_QUERY_KEY,
  describeApiError,
  fetchApiInstitutionSettings,
  fetchApiUsers,
  saveApiUser,
  submitApiDataSubjectRequest,
  updateApiAiProcessingConsent,
  updateApiDocumentApprovalPolicy,
  updateApiInstitution,
  updateApiInstitutionQuotas,
  updateApiInstitutionRetention,
} from "./admin-api"

/** Telas de equipe e instituição ligadas à API real (FE-20). */

const EMPTY_USERS: User[] = []

/**
 * Ao abrir a tela, recarrega dados que já estavam em cache (outro administrador pode
 * ter alterado algo). Sem cache, o próprio `useQuery` já faz a primeira busca.
 */

function useRefreshCachedOnMount<T>(
  queryKey: QueryKey,

  query: UseQueryResult<T>,
): void {
  const queryClient = useQueryClient()

  const refreshed = useRef(false)

  useEffect(() => {
    if (refreshed.current) return

    refreshed.current = true

    if (queryClient.getQueryData(queryKey) !== undefined) {
      void query.refetch().catch(() => undefined)
    }
  }, [queryClient, queryKey, query])
}

export function ApiUsersPage({
  currentUser,

  notify,
}: {
  currentUser: User

  notify: (message: string) => void
}) {
  // A chave inclui a instituição: o cache não vaza entre sessões de instituições distintas.

  const queryKey = useMemo(
    () => [...USERS_QUERY_KEY, currentUser.institutionId],

    [currentUser.institutionId],
  )

  const usersQuery = useQuery<User[]>({
    queryKey,

    queryFn: fetchApiUsers,

    initialData: EMPTY_USERS,
  })

  useRefreshCachedOnMount(queryKey, usersQuery)

  const users = usersQuery.data

  const saveMutation = useMutation({
    mutationFn: (input: CreateUserWithPasswordInput) =>
      saveApiUser(
        input,

        users.find((item) => item.id === input.id),
      ),

    onSuccess: async ({ existed }) => {
      notify(
        existed
          ? "Funcionário atualizado."
          : "Funcionário cadastrado. O convite para definir a senha foi enviado por e-mail.",
      )

      await usersQuery.refetch().catch(() => undefined)
    },
  })

  return (
    <UsersPage
      users={users}
      currentUser={currentUser}
      apiMode
      loadError={
        usersQuery.error ? describeApiError(usersQuery.error) : undefined
      }
      save={(input) => saveMutation.mutateAsync(input)}
    />
  )
}

export interface ApiInstitutionPageProps {
  /** Instituição da sessão, exibida enquanto `GET /institution` carrega. */

  institution: Institution

  isAdmin: boolean

  notify: (message: string) => void

  onInstitutionSaved: (institution: Institution) => void
}

export function ApiInstitutionPage({
  institution,

  isAdmin,

  notify,

  onInstitutionSaved,
}: ApiInstitutionPageProps) {
  const queryClient = useQueryClient()

  const queryKey = useMemo(
    () => [...INSTITUTION_QUERY_KEY, institution.id],

    [institution.id],
  )

  const settingsQuery = useQuery<InstitutionSettings | undefined>({
    queryKey,

    queryFn: fetchApiInstitutionSettings,
  })

  useRefreshCachedOnMount(queryKey, settingsQuery)

  const settings = settingsQuery.data

  const teamUsersQueryKey = useMemo(
    () => [...USERS_QUERY_KEY, institution.id],

    [institution.id],
  )

  const teamUsersQuery = useQuery<User[]>({
    queryKey: teamUsersQueryKey,

    queryFn: fetchApiUsers,

    enabled: isAdmin,

    initialData: EMPTY_USERS,
  })

  const storeSettings = (next: InstitutionSettings) => {
    queryClient.setQueryData(queryKey, next)
  }

  const retentionMutation = useMutation({
    mutationFn: updateApiInstitutionRetention,

    onSuccess: (next) => {
      storeSettings(next)

      notify(`Prazo de retenção atualizado para ${next.retentionDays} dias.`)
    },
  })

  const saveMutation = useMutation({
    mutationFn: updateApiInstitution,

    onSuccess: (next) => {
      storeSettings(next)

      onInstitutionSaved(next.institution)

      notify("Dados da instituição atualizados.")
    },
  })

  const quotasMutation = useMutation({
    mutationFn: updateApiInstitutionQuotas,

    onSuccess: (next) => {
      storeSettings(next)

      notify("Cotas da instituição atualizadas.")
    },
  })

  const approvalMutation = useMutation({
    mutationFn: updateApiDocumentApprovalPolicy,

    onSuccess: (allowAuthorSelfApproval) => {
      if (settings) storeSettings({ ...settings, allowAuthorSelfApproval })

      notify(
        allowAuthorSelfApproval
          ? "Autoaprovação de documentos habilitada."
          : "Autoaprovação de documentos desabilitada.",
      )
    },
  })

  const consentMutation = useMutation({
    mutationFn: updateApiAiProcessingConsent,

    onSuccess: (aiProcessingEnabled) => {
      if (settings) storeSettings({ ...settings, aiProcessingEnabled })

      notify(
        aiProcessingEnabled
          ? "Processamento por IA em nuvem autorizado."
          : "Consentimento para IA em nuvem revogado.",
      )
    },
  })

  return (
    <InstitutionPage
      institution={settings?.institution ?? institution}
      isAdmin={isAdmin}
      lockedIdentity
      loadError={
        settingsQuery.error ? describeApiError(settingsQuery.error) : undefined
      }
      save={(updated) => saveMutation.mutateAsync(updated)}
      policies={
        settings
          ? {
              aiProcessingEnabled: settings.aiProcessingEnabled,

              allowAuthorSelfApproval: settings.allowAuthorSelfApproval,

              setAiProcessingEnabled: consentMutation.mutateAsync,

              setAllowAuthorSelfApproval: approvalMutation.mutateAsync,
            }
          : undefined
      }
      usage={settings?.usage}
      quotas={settings?.quotas}
      saveQuotas={(changes) => quotasMutation.mutateAsync(changes)}
      privacy={
        settings
          ? {
              retentionDays: settings.retentionDays,

              teamUsers: teamUsersQuery.data,

              saveRetention: (days) => retentionMutation.mutateAsync(days),

              submitDataSubjectRequest: async (requestType, subjectUserId) => {
                const response = await submitApiDataSubjectRequest(
                  requestType,

                  subjectUserId,
                )

                notify(
                  requestType === "EXPORT"
                    ? "Exportação de dados do titular concluída."
                    : "Solicitação de anonimização concluída.",
                )

                return response
              },
            }
          : undefined
      }
    />
  )
}
