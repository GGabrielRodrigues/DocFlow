import { type ReactNode, useEffect, useMemo, useState } from "react"
import { Icon, type IconName } from "@/components/Icon"
import { Brand, SkipLink, Toast } from "@/components/ui"
import { docflowTypedApi } from "@/lib/api-client"
import {
  type ApiSession,
  loginWithPassword,
  logoutSession,
  restoreSession,
} from "@/lib/api-session"
import { isMockDataSource } from "@/lib/env"
import { firstName, initials, shortRole } from "@/lib/formatters"
import {
  ApiProblemError,
  onGlobalApiError,
  onSessionExpired,
} from "@/lib/http-client"
import { docflowApi } from "@/lib/mock-api"
import { useMutation, useQuery, useQueryClient } from "@/lib/query"
import { Navigate, Route, Routes, useLocation, useNavigate } from "@/lib/router"
import type {
  AuthView,
  CompressionProfile,
  CreateUserWithPasswordInput,
  DocumentItem,
  DocumentStatus,
  Institution,
  MediaItem,
  Page,
  Role,
  SaveTemplateInput,
  Store,
  Template,
  User,
} from "@/lib/types"
import { ApiAuditPage } from "@/modules/admin/ApiAuditPage"
import { ApiDashboardPage } from "@/modules/admin/ApiDashboardPage"
import { ApiGlobalSearchModal } from "@/modules/admin/ApiGlobalSearchModal"
import { AuditPage } from "@/modules/admin/AuditPage"
import { DashboardPage } from "@/modules/admin/DashboardPage"
import { GlobalSearchModal } from "@/modules/admin/GlobalSearchModal"
import { ApiInstitutionPage, ApiUsersPage } from "@/modules/admin/ApiAdminPages"
import { InstitutionPage } from "@/modules/admin/InstitutionPage"
import { UsersPage } from "@/modules/admin/UsersPage"
import { AuthFlow, type LoginAttemptOutcome } from "@/modules/auth/AuthFlow"
import { ApiDocumentWizardPage } from "@/modules/documents/ApiDocumentWizardPage"
import { ApiDocumentsPage } from "@/modules/documents/ApiDocumentsPage"
import { ApiValidationsPage } from "@/modules/documents/ApiValidationsPage"
import { DocumentFormPage } from "@/modules/documents/DocumentFormPage"
import { DocumentsPage } from "@/modules/documents/DocumentsPage"
import { ValidationsPage } from "@/modules/documents/ValidationsPage"
import { MediaPage } from "@/modules/media/MediaPage"
import { useApiCompressionJobs } from "@/modules/media/compression-api"
import {
  MEDIA_QUERY_KEY,
  fetchApiMedia,
  resolveApiMediaUrl,
} from "@/modules/media/media-api"
import {
  createApiMultipartTransport,
  readMediaDurationSeconds,
} from "@/modules/media/multipart-upload"
import { TemplatesPage } from "@/modules/templates/TemplatesPage"
import {
  API_FIELD_FORMATS,
  TEMPLATES_QUERY_KEY,
  fetchApiTemplateVersions,
  fetchApiTemplates,
  saveApiTemplate,
  templateVersionsQueryKey,
  templatesQueryKey,
  toggleApiTemplateStatus,
} from "@/modules/templates/templates-api"
import { ApiTranscriptsPage } from "@/modules/transcripts/ApiTranscriptsPage"
import { TranscriptsPage } from "@/modules/transcripts/TranscriptsPage"
import { setTranscriptsNavigationIntent } from "@/modules/transcripts/transcripts-api"

interface NavItemConfig {
  id: Page
  path: string
  label: string
  icon: IconName
  adminOnly?: boolean
}

const navItems: NavItemConfig[] = [
  { id: "dashboard", path: "/", label: "Visão geral", icon: "grid" },
  { id: "documents", path: "/documents", label: "Documentos", icon: "file" },
  {
    id: "create",
    path: "/documents/new",
    label: "Novo documento",
    icon: "plus",
  },
  { id: "templates", path: "/templates", label: "Modelos", icon: "layers" },
  {
    id: "validations",
    path: "/validations",
    label: "Validações",
    icon: "check",
  },
  { id: "media", path: "/media", label: "Mídias", icon: "video" },
  {
    id: "transcripts",
    path: "/transcripts",
    label: "Transcrições",
    icon: "mic",
  },
  {
    id: "audit",
    path: "/audit",
    label: "Auditoria",
    icon: "history",
    adminOnly: true,
  },
  {
    id: "institution",
    path: "/institution",
    label: "Instituição",
    icon: "building",
  },
  {
    id: "users",
    path: "/users",
    label: "Funcionários",
    icon: "users",
    adminOnly: true,
  },
]

interface UpdateValidationInput {
  id: string
  status: DocumentStatus
}

interface RequestTranscriptionInput {
  mediaId: string
  provider?: string
}

interface UpdateSegmentInput {
  transcriptId: string
  segmentId: string
  text: string
  speaker: string
}

interface RenameSpeakerInput {
  transcriptId: string
  oldSpeaker: string
  newSpeaker: string
}

interface RequestCompressionInput {
  mediaId: string
  profile: CompressionProfile
}

/**
 * Com a API real (padrão), autenticação, sessão e mídias vêm do backend (FE-18).
 * Os demais módulos (documentos, transcrições, usuários...) ainda usam o
 * `mock-api` em memória até serem integrados nas suas issues.
 */
const API_MODE = !isMockDataSource()
const EMPTY_MEDIA: MediaItem[] = []
const EMPTY_TEMPLATES: Template[] = []

function readResetTokenFromUrl(): string {
  if (typeof window === "undefined") return ""
  if (window.location.pathname !== "/reset-password") return ""
  return new URLSearchParams(window.location.search).get("token") ?? ""
}

function toApiInstitutionType(type: Institution["type"]): string {
  return type === "Escola" ? "ESCOLA" : "OUTRA"
}

const pageToPath: Record<Page, string> = {
  dashboard: "/",
  documents: "/documents",
  create: "/documents/new",
  templates: "/templates",
  validations: "/validations",
  media: "/media",
  transcripts: "/transcripts",
  audit: "/audit",
  institution: "/institution",
  users: "/users",
}

export interface ProtectedRouteProps {
  user: User | undefined
  allowedRoles?: Role[]
  children: ReactNode
}

export function ProtectedRoute({
  user,
  allowedRoles,
  children,
}: ProtectedRouteProps) {
  if (!user || user.status !== "Ativo") {
    return <Navigate to="/" replace />
  }
  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to="/" replace />
  }
  return <>{children}</>
}

export function AppShell() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()

  const [currentUserId, setCurrentUserId] = useState<string | null>(null)
  const [initialResetToken] = useState(readResetTokenFromUrl)
  const [authView, setAuthView] = useState<AuthView>(
    initialResetToken ? "reset-password" : "welcome",
  )
  const [pendingInstitutionId, setPendingInstitutionId] =
    useState<string | null>(null)
  const [pendingInstitution, setPendingInstitution] =
    useState<Institution | null>(null)
  const [apiSession, setApiSession] = useState<ApiSession | null>(null)
  const [restoringSession, setRestoringSession] = useState(API_MODE)
  const apiUploadTransport = useMemo(() => createApiMultipartTransport(), [])
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const [toast, setToast] = useState("")

  const { data: store } = useQuery<Store>({
    queryKey: ["docflow-store"],
    queryFn: () => docflowApi.getStore(),
    initialData: docflowApi.getStore(),
  })

  const mediaQuery = useQuery<MediaItem[]>({
    queryKey: MEDIA_QUERY_KEY,
    queryFn: fetchApiMedia,
    initialData: EMPTY_MEDIA,
    enabled: API_MODE && apiSession !== null,
  })

  const apiIsAdmin = apiSession?.user.role === "Administrador da instituição"
  const templatesQuery = useQuery<Template[]>({
    queryKey: templatesQueryKey(apiIsAdmin),
    queryFn: () => fetchApiTemplates(apiIsAdmin),
    initialData: EMPTY_TEMPLATES,
    enabled: API_MODE && apiSession !== null,
  })

  const refreshApiTemplates = (templateId?: string) => {
    if (templateId) {
      queryClient.invalidateQueries({
        queryKey: templateVersionsQueryKey(templateId),
      })
    }
    void templatesQuery.refetch().catch(() => undefined)
  }

  const refreshApiMedia = () => {
    void mediaQuery.refetch().catch(() => undefined)
  }

  useEffect(() => {
    if (!API_MODE) return
    let active = true
    restoreSession()
      .then((session) => {
        if (active && session) setApiSession(session)
      })
      .finally(() => {
        if (active) setRestoringSession(false)
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    return onGlobalApiError((apiError) => {
      const message = apiError.detail || apiError.title
      setToast(
        apiError.requestId && apiError.status >= 500
          ? `${message} (código: ${apiError.requestId})`
          : message,
      )
    })
  }, [])

  useEffect(() => {
    return onSessionExpired(() => {
      setApiSession(null)
      setCurrentUserId(null)
      setAuthView("login")
      setSidebarOpen(false)
      setSearchOpen(false)
      navigate("/")
      setToast("Sua sessão expirou. Faça login novamente para continuar.")
    })
  }, [navigate])

  useEffect(() => {
    if (!currentUserId || API_MODE) return
    const timer = window.setInterval(() => {
      const tokens = docflowApi.getSessionTokens()
      if (!tokens) return
      if (Date.now() >= tokens.expiresAt - 60 * 1000) {
        const refreshed = docflowApi.refreshSession()
        if (!refreshed) {
          docflowApi.expireSession()
        } else {
          queryClient.setQueryData(["docflow-store"], {
            ...docflowApi.getStore(),
          })
        }
      }
    }, 60 * 1000)
    return () => window.clearInterval(timer)
  }, [currentUserId, queryClient])

  useEffect(() => {
    if (!toast) return
    const timer = window.setTimeout(() => setToast(""), 3200)
    return () => window.clearTimeout(timer)
  }, [toast])

  useEffect(() => {
    if (!sidebarOpen) return
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setSidebarOpen(false)
      }
    }
    document.addEventListener("keydown", handleKeyDown)
    return () => document.removeEventListener("keydown", handleKeyDown)
  }, [sidebarOpen])

  useEffect(() => {
    const handleGlobalSearchShortcut = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        setSearchOpen((prev) => !prev)
      }
    }
    document.addEventListener("keydown", handleGlobalSearchShortcut)
    return () =>
      document.removeEventListener("keydown", handleGlobalSearchShortcut)
  }, [])

  const notify = (message: string) => setToast(message)

  // FE-23: com a API, a compressão usa `POST /media/{id}/compress` e polling dos jobs.
  const apiCompression = useApiCompressionJobs({
    enabled: API_MODE && apiSession !== null,
    media: mediaQuery.data,
    onNotify: notify,
  })

  const refreshStore = () => {
    queryClient.setQueryData(["docflow-store"], { ...docflowApi.getStore() })
  }

  const mockUser = useMemo(
    () =>
      store.users.find(
        (user) => user.id === currentUserId && user.status === "Ativo",
      ),
    [currentUserId, store.users],
  )

  const mockInstitution = useMemo(
    () =>
      mockUser
        ? store.institutions.find((item) => item.id === mockUser.institutionId)
        : undefined,
    [mockUser, store.institutions],
  )

  const currentUser = API_MODE ? apiSession?.user : mockUser
  const institution = API_MODE ? apiSession?.institution : mockInstitution

  const navigateToPage = (targetPage: Page) => {
    refreshStore()
    navigate(pageToPath[targetPage])
    setSidebarOpen(false)
  }

  const loginWithApi = async (
    email: string,
    password: string,
  ): Promise<LoginAttemptOutcome> => {
    try {
      const session = await loginWithPassword(email, password)
      setApiSession(session)
      navigate("/")
      return true
    } catch (error) {
      if (error instanceof ApiProblemError) {
        if (error.status === 401) return false
        if (error.status === 403) return "inactive_user"
        if (error.status === 429) return "rate_limited"
      }
      throw error
    }
  }

  const login = (
    email: string,
    password: string,
  ): LoginAttemptOutcome | Promise<LoginAttemptOutcome> => {
    if (API_MODE) return loginWithApi(email, password)
    const attempt = docflowApi.authenticateWithStatus(email, password)
    if (attempt.reason === "inactive_user") {
      return "inactive_user"
    }
    if (!attempt.user) return false
    refreshStore()
    setCurrentUserId(attempt.user.id)
    navigate("/")
    return true
  }

  const demoLogin = () => {
    const user = docflowApi.authenticateDemo()
    if (!user) return
    refreshStore()
    setCurrentUserId(user.id)
    navigate("/")
  }

  const logout = () => {
    if (API_MODE) {
      void logoutSession()
      setApiSession(null)
      queryClient.invalidateQueries({ queryKey: MEDIA_QUERY_KEY })
      queryClient.invalidateQueries({ queryKey: TEMPLATES_QUERY_KEY })
    } else {
      docflowApi.logout(currentUser)
      refreshStore()
    }
    setCurrentUserId(null)
    setAuthView("welcome")
    setSidebarOpen(false)
    navigate("/")
  }

  const createDocumentMutation = useMutation({
    mutationFn: (doc: DocumentItem) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.createDocument(currentUser, doc)
    },
    onSuccess: (doc) => {
      refreshStore()
      notify(
        doc.status === "Em validação"
          ? "Documento enviado para validação."
          : "Rascunho salvo com sucesso.",
      )
      navigate("/documents")
    },
  })

  const updateValidationMutation = useMutation({
    mutationFn: ({ id, status }: UpdateValidationInput) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      docflowApi.updateDocumentStatus(currentUser, id, status)
      return status
    },
    onSuccess: (status) => {
      refreshStore()
      notify(
        status === "Aprovado"
          ? "Documento aprovado."
          : "Documento devolvido ao responsável.",
      )
    },
  })

  const updateInstitutionMutation = useMutation({
    mutationFn: (updated: Institution) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.updateInstitution(currentUser, updated)
    },
    onSuccess: () => {
      refreshStore()
      notify("Dados da instituição atualizados.")
    },
  })

  const saveEmployeeMutation = useMutation({
    mutationFn: (input: CreateUserWithPasswordInput) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.saveEmployee(currentUser, input)
    },
    onSuccess: ({ existed }) => {
      refreshStore()
      notify(
        existed
          ? "Funcionário atualizado."
          : "Funcionário cadastrado com sucesso.",
      )
    },
  })

  const uploadMediaMutation = useMutation({
    mutationFn: (mediaItem: MediaItem) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      // Com a API, o upload já foi concluído pelo transporte multipart; só recarrega.
      if (API_MODE) return mediaItem
      return docflowApi.uploadMedia(currentUser, mediaItem)
    },
    onSuccess: () => {
      if (API_MODE) refreshApiMedia()
      else refreshStore()
      notify("Gravação enviada e adicionada à fila de processamento.")
    },
  })

  const deleteMediaMutation = useMutation({
    mutationFn: async (mediaId: string) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      if (API_MODE) {
        await docflowTypedApi.media.deleteMedia(mediaId)
        return true
      }
      return docflowApi.deleteMedia(currentUser, mediaId)
    },
    onSuccess: () => {
      if (API_MODE) refreshApiMedia()
      else refreshStore()
      notify("Mídia e transcrições derivadas excluídas com sucesso.")
    },
  })

  const cancelMediaJobMutation = useMutation({
    mutationFn: (mediaId: string) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.cancelMediaJob(currentUser, mediaId)
    },
    onSuccess: () => {
      refreshStore()
      notify("Processamento cancelado.")
    },
  })

  const retryMediaJobMutation = useMutation({
    mutationFn: (mediaId: string) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.retryMediaJob(currentUser, mediaId)
    },
    onSuccess: () => {
      refreshStore()
      notify("Reprocessamento iniciado na fila.")
    },
  })

  const requestTranscriptionMutation = useMutation({
    mutationFn: ({ mediaId, provider }: RequestTranscriptionInput) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.requestTranscription(currentUser, mediaId, provider)
    },
    onSuccess: () => {
      refreshStore()
      notify("Transcrição solicitada e adicionada à fila (pt-BR).")
      navigate("/transcripts")
    },
  })

  const cancelTranscriptionJobMutation = useMutation({
    mutationFn: (jobId: string) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.cancelTranscriptionJob(currentUser, jobId)
    },
    onSuccess: () => {
      refreshStore()
      notify("Transcrição cancelada.")
    },
  })

  const retryTranscriptionJobMutation = useMutation({
    mutationFn: (jobId: string) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.retryTranscriptionJob(currentUser, jobId)
    },
    onSuccess: () => {
      refreshStore()
      notify("Reprocessamento da transcrição iniciado.")
    },
  })

  const updateTranscriptSegmentMutation = useMutation({
    mutationFn: ({
      transcriptId,
      segmentId,
      text,
      speaker,
    }: UpdateSegmentInput) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.updateTranscriptSegment(
        currentUser,
        transcriptId,
        segmentId,
        text,
        speaker,
      )
    },
    onSuccess: () => {
      refreshStore()
      notify("Trecho da transcrição atualizado.")
    },
  })

  const renameTranscriptSpeakerMutation = useMutation({
    mutationFn: ({
      transcriptId,
      oldSpeaker,
      newSpeaker,
    }: RenameSpeakerInput) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.renameTranscriptSpeaker(
        currentUser,
        transcriptId,
        oldSpeaker,
        newSpeaker,
      )
    },
    onSuccess: () => {
      refreshStore()
      notify("Falante renomeado em todos os trechos da transcrição.")
    },
  })

  const requestCompressionMutation = useMutation({
    mutationFn: ({ mediaId, profile }: RequestCompressionInput) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.requestVideoCompression(currentUser, mediaId, profile)
    },
    onSuccess: () => {
      refreshStore()
      notify(
        "Compressão adicionada à fila. O arquivo original será preservado.",
      )
    },
  })

  const cancelCompressionJobMutation = useMutation({
    mutationFn: (jobId: string) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.cancelCompressionJob(currentUser, jobId)
    },
    onSuccess: () => {
      refreshStore()
      notify("Compressão cancelada.")
    },
  })

  const retryCompressionJobMutation = useMutation({
    mutationFn: (jobId: string) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      return docflowApi.retryCompressionJob(currentUser, jobId)
    },
    onSuccess: () => {
      refreshStore()
      notify("Reprocessamento da compressão iniciado.")
    },
  })

  const saveTemplateMutation = useMutation({
    mutationFn: async (input: SaveTemplateInput) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      if (API_MODE) return saveApiTemplate(input)
      const { template, isNew } = docflowApi.saveTemplate(currentUser, input)
      return isNew
        ? { kind: "created" as const, template }
        : {
            kind: "published" as const,
            template,
            versionNumber: template.currentVersion ?? 1,
          }
    },
    onSuccess: (result) => {
      if (API_MODE) refreshApiTemplates(result.template.id)
      else refreshStore()
      const { template } = result
      notify(
        result.kind === "created"
          ? `Modelo "${template.name}" criado (v1).`
          : result.kind === "published"
            ? `Nova versão v${result.versionNumber} de "${template.name}" publicada.`
            : result.kind === "metadata"
              ? `Dados do modelo "${template.name}" atualizados.`
              : `Nenhuma alteração em "${template.name}".`,
      )
    },
  })

  const toggleTemplateStatusMutation = useMutation({
    mutationFn: async (templateId: string) => {
      if (!currentUser) throw new Error("Sessão inválida.")
      if (API_MODE) {
        const target = templatesQuery.data.find(
          (item) => item.id === templateId,
        )
        return target ? toggleApiTemplateStatus(target) : null
      }
      return docflowApi.toggleTemplateStatus(currentUser, templateId)
    },
    onSuccess: (updated) => {
      if (API_MODE) refreshApiTemplates()
      else refreshStore()
      if (updated) {
        notify(
          updated.status === "Ativo"
            ? `Modelo "${updated.name}" ativado.`
            : `Modelo "${updated.name}" desativado.`,
        )
      }
    },
  })

  const registerWithApi = async (adminInput: CreateUserWithPasswordInput) => {
    if (!pendingInstitution) {
      throw new Error(
        "Dados da instituição não encontrados. Reinicie o cadastro.",
      )
    }
    const password = adminInput.password ?? ""
    await docflowTypedApi.identity.registerInstitution({
      institution: {
        name: pendingInstitution.name,
        institution_type: toApiInstitutionType(pendingInstitution.type),
        cnpj: pendingInstitution.cnpj,
        email: pendingInstitution.email,
        phone: pendingInstitution.phone.trim() || null,
        address: pendingInstitution.address.trim() || null,
      },
      administrator: {
        name: adminInput.name,
        email: adminInput.email,
        password,
      },
    })
    const session = await loginWithPassword(adminInput.email, password)
    setApiSession(session)
    setPendingInstitution(null)
    setPendingInstitutionId(null)
    navigate("/")
    notify("Instituição e conta criadas com sucesso.")
  }

  const resetPasswordWithApi = async (
    token: string,
    newPassword: string,
  ): Promise<boolean> => {
    try {
      await docflowTypedApi.auth.resetPassword({
        token,
        new_password: newPassword,
      })
    } catch (error) {
      if (
        error instanceof ApiProblemError &&
        (error.status === 400 || error.status === 401)
      ) {
        return false
      }
      throw error
    }
    if (window.location.pathname === "/reset-password") {
      navigate("/", { replace: true })
    }
    notify("Senha redefinida com sucesso. Faça login com sua nova senha.")
    return true
  }

  if (restoringSession) {
    return (
      <div className="auth">
        <main
          id="main-content"
          className="auth__panel"
          tabIndex={-1}
          role="status"
          aria-live="polite"
        >
          <Brand />
          <p className="muted">Carregando sua sessão...</p>
        </main>
      </div>
    )
  }

  if (!currentUser || !institution) {
    return (
      <>
        <AuthFlow
          view={authView}
          setView={setAuthView}
          store={store}
          login={login}
          demoLogin={API_MODE ? undefined : demoLogin}
          pendingInstitutionId={pendingInstitutionId}
          pendingInstitutionName={pendingInstitution?.name}
          initialResetToken={initialResetToken}
          legalNotice={
            API_MODE
              ? "Dados protegidos por instituição · Sessão encerrada ao fechar a aba"
              : undefined
          }
          onInstitutionCreated={(newInstitution) => {
            if (API_MODE) {
              setPendingInstitution(newInstitution)
            } else {
              docflowApi.createInstitution(newInstitution)
              refreshStore()
            }
            setPendingInstitutionId(newInstitution.id)
            setAuthView("first-user")
          }}
          onAdminCreated={(adminInput) => {
            if (API_MODE) return registerWithApi(adminInput)
            const createdAdmin = docflowApi.createFirstAdmin(adminInput)
            refreshStore()
            setCurrentUserId(createdAdmin.id)
            setPendingInstitutionId(null)
            navigate("/")
            notify("Instituição e conta criadas com sucesso.")
          }}
          onRequestPasswordReset={(email) => {
            if (API_MODE) {
              return docflowTypedApi.auth
                .forgotPassword({ email })
                .then(() => ({ sent: true }))
            }
            const result = docflowApi.requestPasswordReset(email)
            refreshStore()
            return result
          }}
          onResetPassword={(token, newPassword) => {
            if (API_MODE) return resetPasswordWithApi(token, newPassword)
            const ok = docflowApi.resetPassword(token, newPassword)
            if (ok) {
              refreshStore()
              notify(
                "Senha redefinida com sucesso. Faça login com sua nova senha.",
              )
            }
            return ok
          }}
        />
        <Toast message={toast} onDismiss={() => setToast("")} />
      </>
    )
  }

  const scopedDocuments = store.documents.filter(
    (item) => item.institutionId === institution.id,
  )
  // Com a API, o usuário logado entra na lista para resolver autor/uploader; a tela de
  // equipe (FE-20) busca a própria lista em `GET /users`.
  const knownUsers = API_MODE ? [currentUser, ...store.users] : store.users
  const scopedUsers = knownUsers.filter(
    (item) => item.institutionId === institution.id,
  )
  // Na API, a listagem já vem filtrada pela instituição e inclui os padrões do sistema.
  const scopedTemplates = API_MODE
    ? templatesQuery.data
    : store.templates.filter((item) => item.institutionId === institution.id)
  const scopedAudits = store.audits.filter(
    (item) => item.institutionId === institution.id,
  )
  const scopedMedia = API_MODE
    ? mediaQuery.data
    : store.media.filter((item) => item.institutionId === institution.id)
  const scopedTranscripts = store.transcripts.filter(
    (item) => item.institutionId === institution.id,
  )
  const scopedTranscriptionJobs = store.transcriptionJobs.filter(
    (item) => item.institutionId === institution.id,
  )
  const scopedCompressionJobs = API_MODE
    ? apiCompression.jobs
    : store.compressionJobs.filter(
        (item) => item.institutionId === institution.id,
      )
  const isAdmin = currentUser.role === "Administrador da instituição"
  const pendingValidationsCount = scopedDocuments.filter(
    (doc) => doc.status === "Em validação",
  ).length

  return (
    <div className="app-shell">
      <SkipLink targetId="main-content" />
      <aside
        className={`sidebar ${sidebarOpen ? "sidebar--open" : ""}`}
        aria-label="Menu lateral institucional"
      >
        <div className="sidebar__top">
          <Brand light />
          <button
            type="button"
            className="icon-button sidebar__close"
            onClick={() => setSidebarOpen(false)}
            aria-label="Fechar menu"
          >
            <Icon name="close" />
          </button>
        </div>
        <nav className="nav" aria-label="Menu principal">
          <span className="nav__label">MENU PRINCIPAL</span>
          {navItems
            .filter((item) => !item.adminOnly || isAdmin)
            .map((item) => {
              const isActive = location.pathname === item.path
              return (
                <button
                  type="button"
                  key={item.id}
                  className={`nav__item ${isActive ? "nav__item--active" : ""}`}
                  aria-current={isActive ? "page" : undefined}
                  onClick={() => navigateToPage(item.id)}
                >
                  <Icon name={item.icon} />
                  <span>{item.label}</span>
                  {item.id === "validations" && pendingValidationsCount > 0 && (
                    <b aria-label={`${pendingValidationsCount} pendentes`}>
                      {pendingValidationsCount}
                    </b>
                  )}
                </button>
              )
            })}
        </nav>
        <div className="sidebar__notice">
          <Icon name="shield" size={18} />
          {API_MODE ? (
            <span>
              <strong>Integração em andamento</strong>
              <small>
                Conta e mídias usam a API; demais módulos ainda em memória.
              </small>
            </span>
          ) : (
            <span>
              <strong>Protótipo demonstrativo</strong>
              <small>Autenticação e dados em memória.</small>
            </span>
          )}
        </div>
        <button
          type="button"
          className="sidebar__profile"
          onClick={logout}
          aria-label={`Encerrar sessão de ${currentUser.name}`}
        >
          <span className="avatar" aria-hidden="true">
            {initials(currentUser.name)}
          </span>
          <span>
            <strong>{currentUser.name}</strong>
            <small>{shortRole(currentUser.role)}</small>
          </span>
          <Icon name="logout" size={18} />
        </button>
      </aside>
      {sidebarOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          onClick={() => setSidebarOpen(false)}
          aria-label="Fechar menu"
        />
      )}
      <div className="main">
        <header className="topbar">
          <button
            type="button"
            className="icon-button menu-button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Abrir menu"
            aria-expanded={sidebarOpen}
          >
            <Icon name="menu" />
          </button>
          <div className="topbar__institution">
            <span className="topbar__icon" aria-hidden="true">
              <Icon name="building" size={18} />
            </span>
            <span>
              <small>INSTITUIÇÃO ATIVA</small>
              <strong>{institution.name}</strong>
            </span>
          </div>
          <div className="topbar__actions">
            <button
              type="button"
              className="topbar__search-btn"
              onClick={() => setSearchOpen(true)}
              aria-label="Abrir busca global"
            >
              <Icon name="search" size={16} />
              <span>Buscar documentos, mídias ou transcrições...</span>
              <kbd>Ctrl+K</kbd>
            </button>
            <div className="topbar__user">
              <span>
                <small>Olá,</small>
                <strong>{firstName(currentUser.name)}</strong>
              </span>
              <span className="avatar avatar--small" aria-hidden="true">
                {initials(currentUser.name)}
              </span>
            </div>
          </div>
        </header>
        <main id="main-content" className="content" tabIndex={-1}>
          <Routes>
            <Route
              path="/"
              element={
                API_MODE ? (
                  <ApiDashboardPage
                    user={currentUser}
                    institution={institution}
                    onNavigate={navigateToPage}
                  />
                ) : (
                  <DashboardPage
                    documents={scopedDocuments}
                    media={scopedMedia}
                    users={scopedUsers}
                    audits={scopedAudits}
                    allUsers={knownUsers}
                    user={currentUser}
                    institution={institution}
                    onNavigate={navigateToPage}
                  />
                )
              }
            />
            <Route
              path="/documents"
              element={
                API_MODE ? (
                  <ApiDocumentsPage
                    currentUser={currentUser}
                    users={knownUsers}
                    onNavigate={navigateToPage}
                    onNotify={notify}
                  />
                ) : (
                  <DocumentsPage
                    documents={scopedDocuments}
                    users={knownUsers}
                    onNavigate={navigateToPage}
                  />
                )
              }
            />
            <Route
              path="/documents/new"
              element={
                API_MODE ? (
                  <ApiDocumentWizardPage
                    templates={scopedTemplates.filter(
                      (tpl) => (tpl.status ?? "Ativo") === "Ativo",
                    )}
                    user={currentUser}
                    onNavigate={navigateToPage}
                    onOpenTranscript={(transcriptId) => {
                      setTranscriptsNavigationIntent({
                        openTranscriptId: transcriptId,
                      })
                      navigate("/transcripts")
                    }}
                    onNotify={notify}
                  />
                ) : (
                  <DocumentFormPage
                    templates={scopedTemplates.filter(
                      (tpl) => (tpl.status ?? "Ativo") === "Ativo",
                    )}
                    transcripts={scopedTranscripts}
                    user={currentUser}
                    save={(doc) => createDocumentMutation.mutate(doc)}
                    onNavigate={navigateToPage}
                  />
                )
              }
            />
            <Route
              path="/templates"
              element={
                <TemplatesPage
                  templates={scopedTemplates}
                  isAdmin={isAdmin}
                  onUse={() => navigateToPage("create")}
                  onSaveTemplate={(input) => saveTemplateMutation.mutate(input)}
                  onToggleStatus={(templateId) =>
                    toggleTemplateStatusMutation.mutate(templateId)
                  }
                  loadVersions={API_MODE ? fetchApiTemplateVersions : undefined}
                  fieldFormats={API_MODE ? API_FIELD_FORMATS : undefined}
                  allowChangeNote={!API_MODE}
                />
              }
            />
            <Route
              path="/validations"
              element={
                API_MODE ? (
                  <ApiValidationsPage
                    currentUser={currentUser}
                    users={knownUsers}
                    isAdmin={isAdmin}
                    onNotify={notify}
                  />
                ) : (
                  <ValidationsPage
                    documents={scopedDocuments}
                    users={knownUsers}
                    isAdmin={isAdmin}
                    currentUser={currentUser}
                    update={(id, status) =>
                      updateValidationMutation.mutate({ id, status })
                    }
                  />
                )
              }
            />
            <Route
              path="/media"
              element={
                <MediaPage
                  media={scopedMedia}
                  compressionJobs={scopedCompressionJobs}
                  users={knownUsers}
                  currentUser={currentUser}
                  onNavigate={navigateToPage}
                  uploadTransport={API_MODE ? apiUploadTransport : undefined}
                  readMediaDuration={
                    API_MODE ? readMediaDurationSeconds : undefined
                  }
                  resolveMediaUrl={
                    API_MODE
                      ? (item, purpose) => resolveApiMediaUrl(item.id, purpose)
                      : undefined
                  }
                  onUpload={(mediaItem) =>
                    uploadMediaMutation.mutate(mediaItem)
                  }
                  onDelete={(mediaId) => deleteMediaMutation.mutate(mediaId)}
                  onCancelJob={(mediaId) =>
                    API_MODE
                      ? notify(
                          "Cancelar o processamento de uma mídia ainda não está disponível.",
                        )
                      : cancelMediaJobMutation.mutate(mediaId)
                  }
                  onRetryJob={(mediaId) =>
                    API_MODE
                      ? notify(
                          "Para reprocessar, exclua a mídia e envie o arquivo novamente.",
                        )
                      : retryMediaJobMutation.mutate(mediaId)
                  }
                  // Com a API, a solicitação e o editor ficam na tela de transcrições
                  // (FE-19); a compressão usa a API desde a FE-23.
                  onRequestTranscription={
                    API_MODE
                      ? (mediaId) => {
                          setTranscriptsNavigationIntent({
                            requestMediaId: mediaId,
                          })
                          navigate("/transcripts")
                        }
                      : (mediaId) =>
                          requestTranscriptionMutation.mutate({ mediaId })
                  }
                  onOpenTranscript={
                    API_MODE
                      ? (_mediaId, transcriptId) => {
                          setTranscriptsNavigationIntent({
                            openTranscriptId: transcriptId,
                          })
                          navigate("/transcripts")
                        }
                      : undefined
                  }
                  onRequestCompression={
                    API_MODE
                      ? apiCompression.request
                      : (mediaId, profile) =>
                          requestCompressionMutation.mutate({
                            mediaId,
                            profile,
                          })
                  }
                  onCancelCompressionJob={
                    API_MODE
                      ? apiCompression.cancel
                      : (jobId) => cancelCompressionJobMutation.mutate(jobId)
                  }
                  onRetryCompressionJob={
                    API_MODE
                      ? apiCompression.retry
                      : (jobId) => retryCompressionJobMutation.mutate(jobId)
                  }
                  advanceCompressionJobs={
                    API_MODE ? apiCompression.advance : undefined
                  }
                  onDownload={API_MODE ? undefined : () => refreshStore()}
                  onRefresh={API_MODE ? refreshApiMedia : refreshStore}
                  onNotify={notify}
                />
              }
            />
            {/* FE-19: com a API, a tela de transcrições busca os próprios dados. */}
            {API_MODE && (
              <Route
                path="/transcripts"
                element={
                  <ApiTranscriptsPage
                    media={scopedMedia}
                    users={knownUsers}
                    currentUser={currentUser}
                    onNavigate={navigateToPage}
                    onNotify={notify}
                    onMediaChanged={refreshApiMedia}
                  />
                }
              />
            )}
            <Route
              path="/transcripts"
              element={
                <TranscriptsPage
                  transcripts={scopedTranscripts}
                  jobs={scopedTranscriptionJobs}
                  media={scopedMedia}
                  users={knownUsers}
                  currentUser={currentUser}
                  onNavigate={navigateToPage}
                  onRequestTranscription={(mediaId, provider) =>
                    requestTranscriptionMutation.mutate({ mediaId, provider })
                  }
                  onCancelTranscriptionJob={(jobId) =>
                    cancelTranscriptionJobMutation.mutate(jobId)
                  }
                  onRetryTranscriptionJob={(jobId) =>
                    retryTranscriptionJobMutation.mutate(jobId)
                  }
                  onUpdateSegment={(transcriptId, segmentId, text, speaker) =>
                    updateTranscriptSegmentMutation.mutate({
                      transcriptId,
                      segmentId,
                      text,
                      speaker,
                    })
                  }
                  onRenameSpeaker={(transcriptId, oldSpeaker, newSpeaker) =>
                    renameTranscriptSpeakerMutation.mutate({
                      transcriptId,
                      oldSpeaker,
                      newSpeaker,
                    })
                  }
                  onExportTranscript={(transcriptId, format, fileName) => {
                    docflowApi.recordTranscriptExport(
                      currentUser,
                      transcriptId,
                      format,
                    )
                    refreshStore()
                    notify(`Transcrição exportada: "${fileName}".`)
                  }}
                  onRefresh={refreshStore}
                  onNotify={notify}
                />
              }
            />
            <Route
              path="/audit"
              element={
                <ProtectedRoute
                  user={currentUser}
                  allowedRoles={["Administrador da instituição"]}
                >
                  {API_MODE ? (
                    <ApiAuditPage />
                  ) : (
                    <AuditPage audits={scopedAudits} users={knownUsers} />
                  )}
                </ProtectedRoute>
              }
            />
            <Route
              path="/institution"
              element={
                API_MODE ? (
                  <ApiInstitutionPage
                    institution={institution}
                    isAdmin={isAdmin}
                    notify={notify}
                    onInstitutionSaved={(updated) =>
                      setApiSession((session) =>
                        session
                          ? { ...session, institution: updated }
                          : session,
                      )
                    }
                  />
                ) : (
                  <InstitutionPage
                    institution={institution}
                    isAdmin={isAdmin}
                    save={(updated) =>
                      updateInstitutionMutation.mutate(updated)
                    }
                  />
                )
              }
            />
            <Route
              path="/users"
              element={
                <ProtectedRoute
                  user={currentUser}
                  allowedRoles={["Administrador da instituição"]}
                >
                  {API_MODE ? (
                    <ApiUsersPage currentUser={currentUser} notify={notify} />
                  ) : (
                    <UsersPage
                      users={scopedUsers}
                      currentUser={currentUser}
                      save={(userInput) =>
                        saveEmployeeMutation.mutate(userInput)
                      }
                    />
                  )}
                </ProtectedRoute>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
      {searchOpen && API_MODE && (
        <ApiGlobalSearchModal
          onNavigate={navigateToPage}
          onClose={() => setSearchOpen(false)}
        />
      )}
      {searchOpen && !API_MODE && (
        <GlobalSearchModal
          documents={scopedDocuments}
          media={scopedMedia}
          transcripts={scopedTranscripts}
          onNavigate={navigateToPage}
          onClose={() => setSearchOpen(false)}
        />
      )}
      <Toast message={toast} onDismiss={() => setToast("")} />
    </div>
  )
}
