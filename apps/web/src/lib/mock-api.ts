import {
  getRefreshToken,
  notifySessionExpired,
  setAccessToken,
  setRefreshToken,
  setSessionRefreshHandler,
} from "./http-client"
import type {
  AuthAttemptResult,
  CompressionJob,
  CompressionProfile,
  CreateUserWithPasswordInput,
  DocumentItem,
  DocumentStatus,
  Institution,
  MediaItem,
  MediaKind,
  SaveTemplateInput,
  SessionTokens,
  Store,
  Template,
  TranscriptItem,
  TranscriptionJob,
  User,
} from "./types"

export const DEMO_INSTITUTION = 'inst-demo'
export const DEMO_ADMIN = 'user-demo-admin'
export const DEMO_EMPLOYEE = 'user-demo-employee'

export function inferMediaKind(fileName: string, mimeType?: string): MediaKind {
  if (mimeType?.startsWith('audio/')) return 'Áudio'
  const lower = fileName.toLowerCase()
  if (lower.endsWith('.mp3') || lower.endsWith('.wav') || lower.endsWith('.m4a')) {
    return 'Áudio'
  }
  return 'Vídeo'
}

function createInitialStore(): Store {
  return {
    institutions: [
      {
        id: DEMO_INSTITUTION,
        name: 'Escola Municipal Horizonte',
        type: 'Escola',
        cnpj: '12.345.678/0001-90',
        email: 'contato@horizonte.edu.br',
        phone: '(61) 3333-2040',
        address: 'Quadra 12, Área Especial — Brasília, DF',
      },
    ],
    users: [
      {
        id: DEMO_ADMIN,
        institutionId: DEMO_INSTITUTION,
        name: 'Marina Carvalho',
        email: 'marina@demo.com',
        role: 'Administrador da instituição',
        status: 'Ativo',
      },
      {
        id: DEMO_EMPLOYEE,
        institutionId: DEMO_INSTITUTION,
        name: 'Rafael Nunes',
        email: 'rafael@horizonte.edu.br',
        role: 'Funcionário',
        status: 'Ativo',
      },
    ],
    documents: [
      {
        id: 'doc-1',
        institutionId: DEMO_INSTITUTION,
        title: 'Ata da reunião pedagógica — Maio',
        type: 'Ata',
        content: 'Registro da reunião pedagógica mensal com a equipe docente.',
        status: 'Aprovado',
        authorId: DEMO_ADMIN,
        updatedAt: '2025-05-22T14:30:00.000Z',
      },
      {
        id: 'doc-2',
        institutionId: DEMO_INSTITUTION,
        title: 'Ofício de solicitação de materiais',
        type: 'Ofício',
        content: 'Solicitação de materiais para as atividades do segundo semestre.',
        status: 'Em validação',
        authorId: DEMO_EMPLOYEE,
        updatedAt: '2025-05-24T10:15:00.000Z',
      },
      {
        id: 'doc-3',
        institutionId: DEMO_INSTITUTION,
        title: 'Prestação de contas — Abril',
        type: 'Prestação de contas',
        content: 'Consolidação das despesas e comprovantes do mês de abril.',
        status: 'Rascunho',
        authorId: DEMO_ADMIN,
        updatedAt: '2025-05-25T08:40:00.000Z',
      },
    ],
    templates: [
      {
        id: 'tpl-1',
        institutionId: DEMO_INSTITUTION,
        name: 'Ata de reunião',
        type: 'Ata',
        description: 'Modelo padrão para reuniões pedagógicas e administrativas.',
        isSystemDefault: true,
        status: 'Ativo',
        currentVersion: 1,
        updatedAt: '2025-05-01T10:00:00.000Z',
        versions: [
          {
            versionNumber: 1,
            createdAt: '2025-05-01T10:00:00.000Z',
            changeNote: 'Versão inicial padrão do sistema',
            fields: [
              {
                id: 'f-ata-1',
                key: 'data_reuniao',
                label: 'Data da reunião',
                format: 'Data',
                required: true,
                hint: 'Informe a data em formato DD/MM/AAAA.',
              },
              {
                id: 'f-ata-2',
                key: 'participantes',
                label: 'Participantes presentes',
                format: 'Lista',
                required: true,
                hint: 'Nomes e cargos dos presentes.',
              },
              {
                id: 'f-ata-3',
                key: 'pauta',
                label: 'Pauta discutida',
                format: 'Texto',
                required: true,
              },
              {
                id: 'f-ata-4',
                key: 'encaminhamentos',
                label: 'Decisões e encaminhamentos',
                format: 'Lista',
                required: true,
                hint: 'Inclua responsável e prazo para cada ação.',
              },
            ],
          },
        ],
      },
      {
        id: 'tpl-2',
        institutionId: DEMO_INSTITUTION,
        name: 'Ofício institucional',
        type: 'Ofício',
        description: 'Modelo padrão para comunicação oficial com órgãos e fornecedores.',
        isSystemDefault: true,
        status: 'Ativo',
        currentVersion: 1,
        updatedAt: '2025-05-01T10:00:00.000Z',
        versions: [
          {
            versionNumber: 1,
            createdAt: '2025-05-01T10:00:00.000Z',
            changeNote: 'Versão inicial padrão do sistema',
            fields: [
              {
                id: 'f-ofi-1',
                key: 'numero_oficio',
                label: 'Número do ofício',
                format: 'Texto',
                required: true,
              },
              {
                id: 'f-ofi-2',
                key: 'destinatario',
                label: 'Destinatário / Órgão',
                format: 'Texto',
                required: true,
              },
              {
                id: 'f-ofi-3',
                key: 'assunto',
                label: 'Assunto',
                format: 'Texto',
                required: true,
              },
              {
                id: 'f-ofi-4',
                key: 'corpo',
                label: 'Texto da solicitação',
                format: 'Texto',
                required: true,
              },
            ],
          },
        ],
      },
      {
        id: 'tpl-3',
        institutionId: DEMO_INSTITUTION,
        name: 'Prestação mensal',
        type: 'Prestação de contas',
        description: 'Modelo institucional com despesas, comprovantes e saldo mensal.',
        isSystemDefault: false,
        status: 'Ativo',
        currentVersion: 1,
        updatedAt: '2025-05-12T15:20:00.000Z',
        versions: [
          {
            versionNumber: 1,
            createdAt: '2025-05-12T15:20:00.000Z',
            changeNote: 'Estrutura inicial da instituição',
            fields: [
              {
                id: 'f-pc-1',
                key: 'mes_referencia',
                label: 'Mês de referência',
                format: 'Texto',
                required: true,
              },
              {
                id: 'f-pc-2',
                key: 'valor_total',
                label: 'Valor total executado',
                format: 'Moeda',
                required: true,
              },
              {
                id: 'f-pc-3',
                key: 'observacoes',
                label: 'Observações complementares',
                format: 'Texto',
                required: false,
              },
            ],
          },
        ],
      },
    ],
    audits: [
      {
        id: 'audit-1',
        institutionId: DEMO_INSTITUTION,
        userId: DEMO_EMPLOYEE,
        action: 'Documento encaminhado',
        detail: 'Ofício de solicitação de materiais enviado para validação',
        date: '2025-05-24T10:15:00.000Z',
      },
      {
        id: 'audit-2',
        institutionId: DEMO_INSTITUTION,
        userId: DEMO_ADMIN,
        action: 'Documento aprovado',
        detail: 'Ata da reunião pedagógica — Maio',
        date: '2025-05-22T14:30:00.000Z',
      },
    ],
    media: [
      {
        id: 'media-1',
        institutionId: DEMO_INSTITUTION,
        title: 'Reunião Pedagógica — Maio',
        fileName: 'reuniao-pedagogica-maio.mp4',
        kind: 'Vídeo',
        mimeType: 'video/mp4',
        durationSeconds: 3420,
        sizeBytes: 420 * 1024 * 1024,
        status: 'Transcrito',
        progressPercent: 100,
        uploadedBy: DEMO_ADMIN,
        createdAt: '2025-05-22T13:00:00.000Z',
      },
      {
        id: 'media-2',
        institutionId: DEMO_INSTITUTION,
        title: 'Conselho Escolar — Planejamento Semestral',
        fileName: 'conselho-escolar-semestral.mp4',
        kind: 'Vídeo',
        mimeType: 'video/mp4',
        durationSeconds: 2715,
        sizeBytes: 310 * 1024 * 1024,
        status: 'Pronto',
        progressPercent: 100,
        uploadedBy: DEMO_EMPLOYEE,
        createdAt: '2025-05-24T09:10:00.000Z',
      },
      {
        id: 'media-3',
        institutionId: DEMO_INSTITUTION,
        title: 'Comissão de Prestação de Contas — Maio',
        fileName: 'comissao-prestacao-maio.m4a',
        kind: 'Áudio',
        mimeType: 'audio/mp4',
        durationSeconds: 1980,
        sizeBytes: 64 * 1024 * 1024,
        status: 'Em processamento',
        progressPercent: 55,
        jobId: 'job-media-3',
        uploadedBy: DEMO_ADMIN,
        createdAt: '2025-05-25T11:20:00.000Z',
      },
    ],
    transcripts: [
      {
        id: 'tr-1',
        institutionId: DEMO_INSTITUTION,
        mediaId: 'media-1',
        title: 'Transcrição — Reunião Pedagógica — Maio',
        language: 'pt-BR',
        speakersCount: 2,
        updatedAt: '2025-05-22T14:00:00.000Z',
        segments: [
          {
            id: 'seg-1',
            speaker: 'Marina Carvalho',
            startTime: '00:00:12',
            endTime: '00:00:28',
            text: 'Bom dia a todos. Vamos iniciar a pauta pedagógica do mês de maio revisando o calendário.',
            confidence: 0.98,
          },
          {
            id: 'seg-2',
            speaker: 'Rafael Nunes',
            startTime: '00:00:29',
            endTime: '00:00:46',
            text: 'Os materiais didáticos do segundo semestre já foram levantados junto aos professores.',
            confidence: 0.95,
          },
          {
            id: 'seg-3',
            speaker: 'Marina Carvalho',
            startTime: '00:00:47',
            endTime: '00:01:05',
            text: 'Precisamos confirmar o orçamento da feira de ciências até sexta-feira com a secretaria.',
            confidence: 0.72,
          },
        ],
      },
    ],
    transcriptionJobs: [
      {
        id: 'tjob-1',
        institutionId: DEMO_INSTITUTION,
        mediaId: 'media-1',
        mediaTitle: 'Reunião Pedagógica — Maio',
        language: 'pt-BR',
        provider: 'Deepgram Nova-3',
        diarization: true,
        status: 'Concluído',
        progressPercent: 100,
        requestedBy: DEMO_ADMIN,
        createdAt: '2025-05-22T13:45:00.000Z',
        updatedAt: '2025-05-22T14:00:00.000Z',
        transcriptId: 'tr-1',
      },
    ],
    compressionJobs: [],
  }
}

export interface PasswordResetEntry {
  userId: string
  expiresAt: number
}

export interface PasswordResetRequestResult {
  sent: boolean
  demoToken?: string
}

let memoryStore: Store = createInitialStore()
let activeSessionUserId: string | null = null
let activeSessionTokens: SessionTokens | null = null
const passwordResetTokens = new Map<string, PasswordResetEntry>()

/**
 * Verificador efêmero de credenciais de demonstração em memória.
 * Senhas nunca fazem parte da entidade `User` nem são persistidas em `localStorage`.
 */
const demoCredentialMap = new Map<string, string>([
  [DEMO_ADMIN, "demo123"],
  [DEMO_EMPLOYEE, "demo123"],
])

function issueSessionTokens(user: User): SessionTokens {
  const accessToken = `demo-jwt-${user.id}-${crypto.randomUUID().slice(0, 8)}`
  const refreshToken = `demo-refresh-${user.id}-${crypto.randomUUID().slice(0, 8)}`
  const expiresAt = Date.now() + 15 * 60 * 1000
  activeSessionUserId = user.id
  activeSessionTokens = {
    accessToken,
    refreshToken,
    expiresAt,
  }
  setAccessToken(accessToken)
  setRefreshToken(refreshToken)
  setSessionRefreshHandler(() => docflowApi.refreshSession())
  return activeSessionTokens
}

export function resetMemoryStore(): void {
  memoryStore = createInitialStore()
  demoCredentialMap.clear()
  demoCredentialMap.set(DEMO_ADMIN, "demo123")
  demoCredentialMap.set(DEMO_EMPLOYEE, "demo123")
  passwordResetTokens.clear()
  activeSessionUserId = null
  activeSessionTokens = null
  setAccessToken(null)
  setRefreshToken(null)
  setSessionRefreshHandler(null)
}

export function getStoreSnapshot(): Store {
  return memoryStore
}

function recordAudit(user: User, action: string, detail: string): void {
  memoryStore = {
    ...memoryStore,
    audits: [
      {
        id: crypto.randomUUID(),
        institutionId: user.institutionId,
        userId: user.id,
        action,
        detail,
        date: new Date().toISOString(),
      },
      ...memoryStore.audits,
    ],
  }
}

export const docflowApi = {
  getStore(): Store {
    return memoryStore
  },

  getSessionTokens(): SessionTokens | null {
    return activeSessionTokens
  },

  authenticateWithStatus(email: string, password: string): AuthAttemptResult {
    const normalizedEmail = email.trim().toLowerCase()
    const matchedUser = memoryStore.users.find(
      (item) => item.email.toLowerCase() === normalizedEmail,
    )
    if (!matchedUser) {
      return { user: null, reason: "invalid_credentials" }
    }
    const expectedPassword = demoCredentialMap.get(matchedUser.id)
    if (!expectedPassword || expectedPassword !== password) {
      return { user: null, reason: "invalid_credentials" }
    }
    if (matchedUser.status !== "Ativo") {
      return { user: null, reason: "inactive_user" }
    }

    issueSessionTokens(matchedUser)
    recordAudit(matchedUser, "Acesso realizado", "Usuário entrou na aplicação")
    return { user: matchedUser }
  },

  authenticate(email: string, password: string): User | null {
    return this.authenticateWithStatus(email, password).user
  },

  authenticateDemo(): User | null {
    const demoUser = memoryStore.users.find(
      (user) => user.id === DEMO_ADMIN && user.status === "Ativo",
    )
    if (!demoUser) return null
    issueSessionTokens(demoUser)
    recordAudit(
      demoUser,
      "Acesso demonstrativo",
      "Sessão de demonstração iniciada",
    )
    return demoUser
  },

  refreshSession(): string | null {
    const currentRefreshToken = getRefreshToken()
    if (
      !activeSessionUserId ||
      !activeSessionTokens ||
      !currentRefreshToken ||
      currentRefreshToken !== activeSessionTokens.refreshToken
    ) {
      activeSessionUserId = null
      activeSessionTokens = null
      return null
    }
    const user = memoryStore.users.find(
      (item) => item.id === activeSessionUserId && item.status === "Ativo",
    )
    if (!user) {
      activeSessionUserId = null
      activeSessionTokens = null
      return null
    }
    const nextTokens = issueSessionTokens(user)
    recordAudit(
      user,
      "Sessão renovada",
      "Par de tokens (access_token + refresh_token) rotacionado",
    )
    return nextTokens.accessToken
  },

  expireSession(): void {
    activeSessionUserId = null
    activeSessionTokens = null
    notifySessionExpired()
  },

  requestPasswordReset(email: string): PasswordResetRequestResult {
    const normalizedEmail = email.trim().toLowerCase()
    const user = memoryStore.users.find(
      (item) =>
        item.email.toLowerCase() === normalizedEmail && item.status === "Ativo",
    )
    if (!user) {
      return { sent: true }
    }
    const token = `RST-${crypto.randomUUID().slice(0, 8).toUpperCase()}`
    passwordResetTokens.set(token, {
      userId: user.id,
      expiresAt: Date.now() + 60 * 60 * 1000,
    })
    recordAudit(
      user,
      "Recuperação de senha solicitada",
      `Token de uso único enviado para ${user.email}`,
    )
    return { sent: true, demoToken: token }
  },

  resetPassword(token: string, newPassword: string): boolean {
    const trimmedToken = token.trim()
    if (!trimmedToken || newPassword.length < 6) return false
    const entry = passwordResetTokens.get(trimmedToken)
    if (!entry) return false
    if (Date.now() > entry.expiresAt) {
      passwordResetTokens.delete(trimmedToken)
      return false
    }
    const user = memoryStore.users.find(
      (item) => item.id === entry.userId && item.status === "Ativo",
    )
    if (!user) {
      passwordResetTokens.delete(trimmedToken)
      return false
    }
    demoCredentialMap.set(user.id, newPassword)
    passwordResetTokens.delete(trimmedToken)
    recordAudit(
      user,
      "Senha redefinida",
      "Senha atualizada por meio de token de uso único",
    )
    return true
  },

  logout(currentUser: User | null | undefined): void {
    if (currentUser) {
      recordAudit(currentUser, "Sessão encerrada", "Usuário saiu da aplicação")
    }
    activeSessionUserId = null
    activeSessionTokens = null
    setAccessToken(null)
    setRefreshToken(null)
  },

  createInstitution(newInstitution: Institution): Institution {
    memoryStore = {
      ...memoryStore,
      institutions: [...memoryStore.institutions, newInstitution],
    }
    return newInstitution
  },

  createFirstAdmin(input: CreateUserWithPasswordInput): User {
    const user: User = {
      id: input.id || crypto.randomUUID(),
      institutionId: input.institutionId,
      name: input.name.trim(),
      email: input.email.trim(),
      role: input.role,
      status: input.status,
    }
    if (input.password) {
      demoCredentialMap.set(user.id, input.password)
    }

    memoryStore = {
      ...memoryStore,
      users: [...memoryStore.users, user],
      templates: [
        ...memoryStore.templates,
        {
          id: crypto.randomUUID(),
          institutionId: user.institutionId,
          name: "Ata de reunião",
          type: "Ata",
          description: "Modelo base para reuniões administrativas.",
        },
        {
          id: crypto.randomUUID(),
          institutionId: user.institutionId,
          name: "Ofício institucional",
          type: "Ofício",
          description: "Modelo para comunicações oficiais.",
        },
      ],
      audits: [
        {
          id: crypto.randomUUID(),
          institutionId: user.institutionId,
          userId: user.id,
          action: "Conta criada",
          detail: "Primeiro administrador da instituição cadastrado",
          date: new Date().toISOString(),
        },
        ...memoryStore.audits,
      ],
    }
    issueSessionTokens(user)
    return user
  },

  createDocument(currentUser: User, doc: DocumentItem): DocumentItem {
    memoryStore = {
      ...memoryStore,
      documents: [doc, ...memoryStore.documents],
      audits: [
        {
          id: crypto.randomUUID(),
          institutionId: currentUser.institutionId,
          userId: currentUser.id,
          action: doc.status === 'Em validação' ? 'Documento encaminhado' : 'Documento criado',
          detail: doc.title,
          date: new Date().toISOString(),
        },
        ...memoryStore.audits,
      ],
    }
    return doc
  },

  updateDocumentStatus(currentUser: User, id: string, status: DocumentStatus): void {
    const doc = memoryStore.documents.find((item) => item.id === id)
    memoryStore = {
      ...memoryStore,
      documents: memoryStore.documents.map((item) =>
        item.id === id ? { ...item, status, updatedAt: new Date().toISOString() } : item,
      ),
      audits: [
        {
          id: crypto.randomUUID(),
          institutionId: currentUser.institutionId,
          userId: currentUser.id,
          action: status === 'Aprovado' ? 'Documento aprovado' : 'Documento devolvido',
          detail: doc?.title || 'Documento',
          date: new Date().toISOString(),
        },
        ...memoryStore.audits,
      ],
    }
  },

  updateInstitution(currentUser: User, updated: Institution): Institution {
    memoryStore = {
      ...memoryStore,
      institutions: memoryStore.institutions.map((item) =>
        item.id === updated.id ? updated : item,
      ),
    }
    recordAudit(currentUser, 'Instituição atualizada', 'Dados básicos da instituição foram alterados')
    return updated
  },

  saveEmployee(
    currentUser: User,
    input: CreateUserWithPasswordInput,
  ): { user: User; existed: boolean } {
    const userId = input.id || crypto.randomUUID()
    const existingUser = memoryStore.users.find((item) => item.id === userId)
    const exists = Boolean(existingUser)

    // RN-02: impede inativar ou rebaixar o último Administrador ativo da instituição
    if (
      existingUser &&
      existingUser.role === 'Administrador da instituição' &&
      existingUser.status === 'Ativo' &&
      (input.role !== 'Administrador da instituição' || input.status !== 'Ativo')
    ) {
      const otherActiveAdmins = memoryStore.users.filter(
        (item) =>
          item.institutionId === existingUser.institutionId &&
          item.id !== existingUser.id &&
          item.role === 'Administrador da instituição' &&
          item.status === 'Ativo',
      )
      if (otherActiveAdmins.length === 0) {
        throw new Error(
          'A instituição deve manter ao menos um Administrador ativo.',
        )
      }
    }

    const user: User = {
      id: userId,
      institutionId: input.institutionId,
      name: input.name.trim(),
      email: input.email.trim(),
      role: input.role,
      status: input.status,
    }
    if (input.password) {
      demoCredentialMap.set(user.id, input.password)
    } else if (!demoCredentialMap.has(user.id)) {
      demoCredentialMap.set(user.id, 'demo123')
    }

    memoryStore = {
      ...memoryStore,
      users: exists
        ? memoryStore.users.map((item) => (item.id === user.id ? user : item))
        : [...memoryStore.users, user],
    }
    recordAudit(
      currentUser,
      exists ? 'Funcionário atualizado' : 'Funcionário cadastrado',
      user.name,
    )
    return { user, existed: exists }
  },

  uploadMedia(currentUser: User, mediaItem: MediaItem): MediaItem {
    const enriched: MediaItem = {
      ...mediaItem,
      kind: mediaItem.kind || inferMediaKind(mediaItem.fileName, mediaItem.mimeType),
      progressPercent:
        mediaItem.progressPercent ??
        (mediaItem.status === 'Na fila'
          ? 15
          : mediaItem.status === 'Em processamento'
            ? 40
            : 100),
      jobId: mediaItem.jobId || `job-${mediaItem.id}`,
    }
    memoryStore = {
      ...memoryStore,
      media: [enriched, ...memoryStore.media],
    }
    recordAudit(currentUser, 'Mídia enviada', enriched.title)
    return enriched
  },

  advanceProcessingMedia(institutionId?: string): string[] {
    const completedTitles: string[] = []
    let changed = false

    const updatedMedia = memoryStore.media.map((item) => {
      if (institutionId && item.institutionId !== institutionId) {
        return item
      }
      if (item.status === 'Na fila') {
        changed = true
        return {
          ...item,
          status: 'Em processamento' as const,
          progressPercent: Math.max(30, (item.progressPercent ?? 15) + 25),
        }
      }
      if (item.status === 'Em processamento') {
        changed = true
        const nextProgress = (item.progressPercent ?? 45) + 30
        if (nextProgress >= 100) {
          completedTitles.push(item.title)
          return {
            ...item,
            status: 'Pronto' as const,
            progressPercent: 100,
          }
        }
        return {
          ...item,
          progressPercent: nextProgress,
        }
      }
      return item
    })

    if (changed) {
      memoryStore = {
        ...memoryStore,
        media: updatedMedia,
      }
    }

    return completedTitles
  },

  cancelMediaJob(currentUser: User, mediaId: string): MediaItem | null {
    const target = memoryStore.media.find((item) => item.id === mediaId)
    if (!target) return null

    const updated: MediaItem = {
      ...target,
      status: 'Cancelado',
    }
    memoryStore = {
      ...memoryStore,
      media: memoryStore.media.map((item) => (item.id === mediaId ? updated : item)),
    }
    recordAudit(currentUser, 'Processamento cancelado', target.title)
    return updated
  },

  retryMediaJob(currentUser: User, mediaId: string): MediaItem | null {
    const target = memoryStore.media.find((item) => item.id === mediaId)
    if (!target) return null

    const updated: MediaItem = {
      ...target,
      status: 'Na fila',
      progressPercent: 15,
      errorMessage: undefined,
      jobId: `job-${crypto.randomUUID()}`,
    }
    memoryStore = {
      ...memoryStore,
      media: memoryStore.media.map((item) => (item.id === mediaId ? updated : item)),
    }
    recordAudit(currentUser, 'Reprocessamento solicitado', target.title)
    return updated
  },

  getSignedMediaUrl(
    currentUser: User,
    mediaId: string,
    purpose: 'preview' | 'download',
  ): string {
    const target = memoryStore.media.find((item) => item.id === mediaId)
    const fileName = target?.fileName || 'midia.mp4'
    if (purpose === 'download' && target) {
      recordAudit(currentUser, 'Mídia baixada', target.title)
    }
    if (target?.previewUrl) {
      return target.previewUrl
    }
    return `https://docflow-s3.gabrieldevops.dev.br/media-raw/${currentUser.institutionId}/${mediaId}/${encodeURIComponent(fileName)}?X-Amz-Expires=900&purpose=${purpose}`
  },

  deleteMedia(currentUser: User, mediaId: string): boolean {
    const target = memoryStore.media.find((item) => item.id === mediaId)
    if (!target) return false

    memoryStore = {
      ...memoryStore,
      media: memoryStore.media.filter((item) => item.id !== mediaId),
      transcripts: memoryStore.transcripts.filter((tr) => tr.mediaId !== mediaId),
      transcriptionJobs: memoryStore.transcriptionJobs.filter(
        (job) => job.mediaId !== mediaId,
      ),
    }
    recordAudit(currentUser, 'Mídia excluída', target.title)
    return true
  },

  requestTranscription(
    currentUser: User,
    mediaId: string,
    provider = 'Deepgram Nova-3',
  ): TranscriptionJob | null {
    const mediaItem = memoryStore.media.find(
      (item) =>
        item.id === mediaId && item.institutionId === currentUser.institutionId,
    )
    if (!mediaItem) return null

    const now = new Date().toISOString()
    const job: TranscriptionJob = {
      id: `tjob-${crypto.randomUUID().slice(0, 8)}`,
      institutionId: currentUser.institutionId,
      mediaId: mediaItem.id,
      mediaTitle: mediaItem.title,
      language: 'pt-BR',
      provider,
      diarization: true,
      status: 'Na fila',
      progressPercent: 15,
      requestedBy: currentUser.id,
      createdAt: now,
      updatedAt: now,
    }

    memoryStore = {
      ...memoryStore,
      transcriptionJobs: [job, ...memoryStore.transcriptionJobs],
    }
    recordAudit(
      currentUser,
      'Transcrição solicitada',
      `${mediaItem.title} (${provider} · pt-BR)`,
    )
    return job
  },

  advanceTranscriptionJobs(institutionId?: string): string[] {
    const completedTitles: string[] = []
    const newTranscripts: TranscriptItem[] = []
    const completedMediaIds = new Set<string>()
    let changed = false
    const now = new Date().toISOString()

    const updatedJobs = memoryStore.transcriptionJobs.map((job) => {
      if (institutionId && job.institutionId !== institutionId) {
        return job
      }
      if (job.status === 'Na fila') {
        changed = true
        return {
          ...job,
          status: 'Em processamento' as const,
          progressPercent: Math.max(40, job.progressPercent + 30),
          updatedAt: now,
        }
      }
      if (job.status === 'Em processamento') {
        changed = true
        const nextProgress = job.progressPercent + 35
        if (nextProgress >= 100) {
          const transcriptId = `tr-${crypto.randomUUID().slice(0, 8)}`
          completedTitles.push(job.mediaTitle)
          completedMediaIds.add(job.mediaId)
          newTranscripts.push({
            id: transcriptId,
            institutionId: job.institutionId,
            mediaId: job.mediaId,
            title: `Transcrição — ${job.mediaTitle}`,
            language: 'pt-BR',
            speakersCount: 2,
            updatedAt: now,
            segments: [
              {
                id: `seg-${crypto.randomUUID().slice(0, 8)}`,
                speaker: 'Falante 1',
                startTime: '00:00:05',
                endTime: '00:00:24',
                text: `Abertura da gravação "${job.mediaTitle}" com apresentação dos pontos de pauta em português (pt-BR).`,
                confidence: 0.96,
              },
              {
                id: `seg-${crypto.randomUUID().slice(0, 8)}`,
                speaker: 'Falante 2',
                startTime: '00:00:25',
                endTime: '00:00:48',
                text: 'Encaminhamentos e prazos definidos pela equipe para registro na ata institucional.',
                confidence: 0.92,
              },
            ],
          })
          return {
            ...job,
            status: 'Concluído' as const,
            progressPercent: 100,
            transcriptId,
            updatedAt: now,
          }
        }
        return {
          ...job,
          progressPercent: nextProgress,
          updatedAt: now,
        }
      }
      return job
    })

    if (changed) {
      memoryStore = {
        ...memoryStore,
        transcriptionJobs: updatedJobs,
        transcripts: [...newTranscripts, ...memoryStore.transcripts],
        media: memoryStore.media.map((item) =>
          completedMediaIds.has(item.id)
            ? { ...item, status: 'Transcrito' as const, progressPercent: 100 }
            : item,
        ),
      }
    }

    return completedTitles
  },

  cancelTranscriptionJob(currentUser: User, jobId: string): TranscriptionJob | null {
    const target = memoryStore.transcriptionJobs.find((item) => item.id === jobId)
    if (!target) return null

    const updated: TranscriptionJob = {
      ...target,
      status: 'Cancelado',
      updatedAt: new Date().toISOString(),
    }
    memoryStore = {
      ...memoryStore,
      transcriptionJobs: memoryStore.transcriptionJobs.map((item) =>
        item.id === jobId ? updated : item,
      ),
    }
    recordAudit(currentUser, 'Transcrição cancelada', target.mediaTitle)
    return updated
  },

  retryTranscriptionJob(currentUser: User, jobId: string): TranscriptionJob | null {
    const target = memoryStore.transcriptionJobs.find((item) => item.id === jobId)
    if (!target) return null

    const updated: TranscriptionJob = {
      ...target,
      status: 'Na fila',
      progressPercent: 15,
      errorMessage: undefined,
      updatedAt: new Date().toISOString(),
    }
    memoryStore = {
      ...memoryStore,
      transcriptionJobs: memoryStore.transcriptionJobs.map((item) =>
        item.id === jobId ? updated : item,
      ),
    }
    recordAudit(currentUser, 'Transcrição reprocessada', target.mediaTitle)
    return updated
  },

  updateTranscriptSegment(
    currentUser: User,
    transcriptId: string,
    segmentId: string,
    text: string,
    speaker: string,
  ): TranscriptItem | null {
    const target = memoryStore.transcripts.find((tr) => tr.id === transcriptId)
    if (!target) return null

    const nextSegments = target.segments.map((seg) =>
      seg.id === segmentId
        ? {
            ...seg,
            text: text.trim() || seg.text,
            speaker: speaker.trim() || seg.speaker,
          }
        : seg,
    )
    const uniqueSpeakers = new Set(nextSegments.map((s) => s.speaker))
    const updated: TranscriptItem = {
      ...target,
      speakersCount: uniqueSpeakers.size,
      updatedAt: new Date().toISOString(),
      segments: nextSegments,
    }

    memoryStore = {
      ...memoryStore,
      transcripts: memoryStore.transcripts.map((tr) =>
        tr.id === transcriptId ? updated : tr,
      ),
    }
    recordAudit(
      currentUser,
      'Trecho de transcrição editado',
      `${target.title} (${segmentId})`,
    )
    return updated
  },

  renameTranscriptSpeaker(
    currentUser: User,
    transcriptId: string,
    oldSpeaker: string,
    newSpeaker: string,
  ): TranscriptItem | null {
    const trimmedNew = newSpeaker.trim()
    if (!trimmedNew) return null
    const target = memoryStore.transcripts.find((tr) => tr.id === transcriptId)
    if (!target) return null

    const nextSegments = target.segments.map((seg) =>
      seg.speaker === oldSpeaker ? { ...seg, speaker: trimmedNew } : seg,
    )
    const uniqueSpeakers = new Set(nextSegments.map((s) => s.speaker))
    const updated: TranscriptItem = {
      ...target,
      speakersCount: uniqueSpeakers.size,
      updatedAt: new Date().toISOString(),
      segments: nextSegments,
    }

    memoryStore = {
      ...memoryStore,
      transcripts: memoryStore.transcripts.map((tr) =>
        tr.id === transcriptId ? updated : tr,
      ),
    }
    recordAudit(
      currentUser,
      'Falante renomeado',
      `${oldSpeaker} → ${trimmedNew} (${target.title})`,
    )
    return updated
  },

  recordTranscriptExport(
    currentUser: User,
    transcriptId: string,
    format: 'txt' | 'docx' | 'srt' | 'vtt',
  ): void {
    const target = memoryStore.transcripts.find((tr) => tr.id === transcriptId)
    if (!target) return
    recordAudit(
      currentUser,
      'Transcrição exportada',
      `${target.title} (${format.toUpperCase()})`,
    )
  },

  requestVideoCompression(
    currentUser: User,
    mediaId: string,
    profile: CompressionProfile,
  ): CompressionJob | null {
    const mediaItem = memoryStore.media.find(
      (item) =>
        item.id === mediaId && item.institutionId === currentUser.institutionId,
    )
    if (!mediaItem) return null

    const profileLabelMap: Record<CompressionProfile, string> = {
      LIGHT: 'Reunião – leve',
      HIGH_QUALITY: 'Alta qualidade',
      AUDIO_ONLY: 'Somente áudio',
    }

    const now = new Date().toISOString()
    const job: CompressionJob = {
      id: `cjob-${crypto.randomUUID().slice(0, 8)}`,
      institutionId: currentUser.institutionId,
      sourceMediaId: mediaItem.id,
      sourceTitle: mediaItem.title,
      sourceFileName: mediaItem.fileName,
      profile,
      profileLabel: profileLabelMap[profile],
      originalSizeBytes: mediaItem.sizeBytes,
      status: 'Na fila',
      progressPercent: 15,
      requestedBy: currentUser.id,
      createdAt: now,
      updatedAt: now,
    }

    memoryStore = {
      ...memoryStore,
      compressionJobs: [job, ...memoryStore.compressionJobs],
    }
    recordAudit(
      currentUser,
      'Compressão solicitada',
      `${mediaItem.title} (${profileLabelMap[profile]})`,
    )
    return job
  },

  advanceCompressionJobs(institutionId?: string): string[] {
    const completedTitles: string[] = []
    const createdMediaItems: MediaItem[] = []
    let changed = false
    const now = new Date().toISOString()

    const ratioByProfile: Record<CompressionProfile, number> = {
      LIGHT: 0.32,
      HIGH_QUALITY: 0.62,
      AUDIO_ONLY: 0.12,
    }

    const suffixByProfile: Record<CompressionProfile, string> = {
      LIGHT: 'leve',
      HIGH_QUALITY: 'alta-qualidade',
      AUDIO_ONLY: 'somente-audio',
    }

    const updatedJobs = memoryStore.compressionJobs.map((job) => {
      if (institutionId && job.institutionId !== institutionId) {
        return job
      }
      if (job.status === 'Na fila') {
        changed = true
        return {
          ...job,
          status: 'Em processamento' as const,
          progressPercent: Math.max(40, job.progressPercent + 30),
          updatedAt: now,
        }
      }
      if (job.status === 'Em processamento') {
        changed = true
        const nextProgress = job.progressPercent + 35
        if (nextProgress >= 100) {
          const sourceMedia = memoryStore.media.find(
            (m) => m.id === job.sourceMediaId,
          )
          const ratio = ratioByProfile[job.profile]
          const compressedSizeBytes = Math.max(
            1024 * 1024,
            Math.round(job.originalSizeBytes * ratio),
          )
          const baseName = job.sourceFileName.replace(/\.[^/.]+$/, '')
          const outputExt = job.profile === 'AUDIO_ONLY' ? 'm4a' : 'mp4'
          const outputFileName = `${baseName}-${suffixByProfile[job.profile]}.${outputExt}`
          const outputMediaId = `media-comp-${crypto.randomUUID().slice(0, 8)}`
          const outputTitle = `${job.sourceTitle} (${job.profileLabel})`

          createdMediaItems.push({
            id: outputMediaId,
            institutionId: job.institutionId,
            title: outputTitle,
            fileName: outputFileName,
            kind: job.profile === 'AUDIO_ONLY' ? 'Áudio' : 'Vídeo',
            mimeType: job.profile === 'AUDIO_ONLY' ? 'audio/mp4' : 'video/mp4',
            durationSeconds: sourceMedia?.durationSeconds ?? 1800,
            sizeBytes: compressedSizeBytes,
            status: 'Pronto',
            progressPercent: 100,
            uploadedBy: job.requestedBy,
            createdAt: now,
          })

          completedTitles.push(outputTitle)
          return {
            ...job,
            status: 'Concluído' as const,
            progressPercent: 100,
            compressedSizeBytes,
            outputMediaId,
            outputFileName,
            updatedAt: now,
          }
        }
        return {
          ...job,
          progressPercent: nextProgress,
          updatedAt: now,
        }
      }
      return job
    })

    if (changed) {
      memoryStore = {
        ...memoryStore,
        compressionJobs: updatedJobs,
        media: [...createdMediaItems, ...memoryStore.media],
      }
    }

    return completedTitles
  },

  cancelCompressionJob(
    currentUser: User,
    jobId: string,
  ): CompressionJob | null {
    const target = memoryStore.compressionJobs.find((item) => item.id === jobId)
    if (!target) return null

    const updated: CompressionJob = {
      ...target,
      status: 'Cancelado',
      updatedAt: new Date().toISOString(),
    }
    memoryStore = {
      ...memoryStore,
      compressionJobs: memoryStore.compressionJobs.map((item) =>
        item.id === jobId ? updated : item,
      ),
    }
    recordAudit(currentUser, 'Compressão cancelada', target.sourceTitle)
    return updated
  },

  retryCompressionJob(
    currentUser: User,
    jobId: string,
  ): CompressionJob | null {
    const target = memoryStore.compressionJobs.find((item) => item.id === jobId)
    if (!target) return null

    const updated: CompressionJob = {
      ...target,
      status: 'Na fila',
      progressPercent: 15,
      errorMessage: undefined,
      updatedAt: new Date().toISOString(),
    }
    memoryStore = {
      ...memoryStore,
      compressionJobs: memoryStore.compressionJobs.map((item) =>
        item.id === jobId ? updated : item,
      ),
    }
    recordAudit(currentUser, 'Compressão reprocessada', target.sourceTitle)
    return updated
  },

  saveTemplate(
    currentUser: User,
    input: SaveTemplateInput,
  ): { template: Template; isNew: boolean } {
    const now = new Date().toISOString()
    const existing = input.id
      ? memoryStore.templates.find((item) => item.id === input.id)
      : undefined

    if (existing) {
      const previousVersions = existing.versions ?? []
      const nextVersionNumber = (existing.currentVersion ?? previousVersions.length) + 1
      const updated: Template = {
        ...existing,
        name: input.name.trim(),
        type: input.type,
        description: input.description.trim(),
        currentVersion: nextVersionNumber,
        updatedAt: now,
        versions: [
          ...previousVersions,
          {
            versionNumber: nextVersionNumber,
            createdAt: now,
            changeNote:
              input.changeNote?.trim() ||
              `Atualização de campos (v${nextVersionNumber})`,
            fields: input.fields,
          },
        ],
      }
      memoryStore = {
        ...memoryStore,
        templates: memoryStore.templates.map((item) =>
          item.id === existing.id ? updated : item,
        ),
      }
      recordAudit(
        currentUser,
        'Nova versão de modelo publicada',
        `${updated.name} (v${nextVersionNumber})`,
      )
      return { template: updated, isNew: false }
    }

    const created: Template = {
      id: `tpl-${crypto.randomUUID().slice(0, 8)}`,
      institutionId: currentUser.institutionId,
      name: input.name.trim(),
      type: input.type,
      description: input.description.trim(),
      isSystemDefault: false,
      status: 'Ativo',
      currentVersion: 1,
      updatedAt: now,
      versions: [
        {
          versionNumber: 1,
          createdAt: now,
          changeNote: input.changeNote?.trim() || 'Versão inicial publicada',
          fields: input.fields,
        },
      ],
    }

    memoryStore = {
      ...memoryStore,
      templates: [created, ...memoryStore.templates],
    }
    recordAudit(currentUser, 'Modelo criado', `${created.name} (v1)`)
    return { template: created, isNew: true }
  },

  toggleTemplateStatus(
    currentUser: User,
    templateId: string,
  ): Template | null {
    const target = memoryStore.templates.find((item) => item.id === templateId)
    if (!target || target.isSystemDefault) return null

    const nextStatus: 'Ativo' | 'Inativo' =
      (target.status ?? 'Ativo') === 'Ativo' ? 'Inativo' : 'Ativo'
    const updated: Template = {
      ...target,
      status: nextStatus,
      updatedAt: new Date().toISOString(),
    }

    memoryStore = {
      ...memoryStore,
      templates: memoryStore.templates.map((item) =>
        item.id === templateId ? updated : item,
      ),
    }
    recordAudit(
      currentUser,
      nextStatus === 'Ativo' ? 'Modelo ativado' : 'Modelo desativado',
      target.name,
    )
    return updated
  },
}
