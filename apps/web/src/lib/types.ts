export type Role = 'Administrador da instituição' | 'Funcionário'

export type Page =
  | 'dashboard'
  | 'documents'
  | 'create'
  | 'templates'
  | 'validations'
  | 'media'
  | 'transcripts'
  | 'audit'
  | 'institution'
  | 'users'

export type AuthView =
  | "welcome"
  | "login"
  | "institution"
  | "first-user"
  | "forgot-password"
  | "reset-password"

export interface SessionTokens {
  accessToken: string
  refreshToken: string
  expiresAt: number
}

export interface AuthAttemptResult {
  user: User | null
  reason?: "invalid_credentials" | "inactive_user"
}

export type DocumentStatus = 'Rascunho' | 'Em validação' | 'Aprovado' | 'Devolvido'

export type MediaStatus =
  | 'Na fila'
  | 'Em processamento'
  | 'Pronto'
  | 'Transcrito'
  | 'Falhou'
  | 'Cancelado'

export type MediaKind = 'Vídeo' | 'Áudio'

export type Institution = {
  id: string
  name: string
  type: 'Escola' | 'Outra instituição'
  cnpj: string
  email: string
  phone: string
  address: string
}

/**
 * Representação segura de um usuário no cliente (`FE-01`).
 * Senhas NUNCA são armazenadas na entidade `User` nem salvas no `localStorage`.
 */
export type User = {
  id: string
  institutionId: string
  name: string
  email: string
  role: Role
  status: 'Ativo' | 'Inativo'
}

export type ExtractedFieldStatus = 'Preenchido' | 'Pendente' | 'Ambíguo'

export interface FieldEvidence {
  transcriptId: string
  transcriptTitle: string
  segmentId: string
  speaker: string
  startTime: string
  endTime: string
  excerpt: string
}

export interface ExtractedField {
  key: string
  label: string
  format: TemplateFieldFormat
  required: boolean
  value: string
  status: ExtractedFieldStatus
  confidence: number | null
  evidences?: FieldEvidence[]
  evidence?: FieldEvidence
  missingNote?: string
  ambiguityNote?: string
}

export type DocumentItem = {
  id: string
  institutionId: string
  title: string
  type: 'Ata' | 'Ofício' | 'Prestação de contas'
  content: string
  status: DocumentStatus
  authorId: string
  updatedAt: string
  templateId?: string
  templateVersion?: number
  sourceTranscriptIds?: string[]
  extractedFields?: ExtractedField[]
}

export type TemplateFieldFormat = 'Texto' | 'Data' | 'Lista' | 'Número' | 'Moeda'

/**
 * Categoria do modelo. Além dos tipos de documento, a API tem modelos padrão de
 * Memorando e aceita categorias livres criadas pela instituição (exibidas como vieram).
 */
export type TemplateCategory = DocumentItem['type'] | 'Memorando' | (string & {})

export interface TemplateField {
  id: string
  key: string
  label: string
  format: TemplateFieldFormat
  required: boolean
  hint?: string
  /** Regras de validação da API (`min_length`, `min_items`...), preservadas entre versões. */
  validation?: Record<string, unknown>
}

export interface TemplateVersion {
  versionNumber: number
  createdAt: string
  changeNote: string
  fields: TemplateField[]
}

export type Template = {
  id: string
  institutionId: string
  name: string
  type: TemplateCategory
  description: string
  isSystemDefault?: boolean
  status?: 'Ativo' | 'Inativo'
  currentVersion?: number
  versions?: TemplateVersion[]
  updatedAt?: string
}

export interface SaveTemplateInput {
  id?: string
  name: string
  type: TemplateCategory
  description: string
  fields: TemplateField[]
  changeNote?: string
}

export type Audit = {
  id: string
  institutionId: string
  userId: string
  action: string
  detail: string
  date: string
}

export type MediaItem = {
  id: string
  institutionId: string
  title: string
  fileName: string
  kind?: MediaKind
  mimeType?: string
  durationSeconds: number
  sizeBytes: number
  status: MediaStatus
  progressPercent?: number
  jobId?: string
  errorMessage?: string
  previewUrl?: string
  uploadedBy: string
  createdAt: string
  /** Transcrição mais recente da mídia (API, BE-25). */
  latestTranscriptId?: string
}

export type TranscriptSegment = {
  id: string
  speaker: string
  /** Identificador do falante na API (`null` quando o trecho não tem falante). */
  speakerId?: string | null
  startTime: string
  endTime: string
  text: string
  confidence: number
}

export type TranscriptSpeaker = {
  id: string
  name: string
}

export type TranscriptItem = {
  id: string
  institutionId: string
  mediaId: string
  title: string
  language: string
  speakersCount: number
  updatedAt: string
  segments: TranscriptSegment[]
  /** Falantes ativos (API); no `mock-api` o nome do falante é a identidade. */
  speakers?: TranscriptSpeaker[]
  /** Total de trechos no servidor (a lista pode estar paginada). */
  segmentsCount?: number
  version?: number
}

export type TranscriptEditEntry = {
  id: string
  version: number
  action: string
  editorId: string
  createdAt: string
  summary: string
}

export type TranscriptionJobStatus =
  | 'Na fila'
  | 'Em processamento'
  | 'Concluído'
  | 'Falhou'
  | 'Cancelado'

export interface TranscriptionJob {
  id: string
  institutionId: string
  mediaId: string
  mediaTitle: string
  language: string
  provider: string
  diarization: boolean
  status: TranscriptionJobStatus
  progressPercent: number
  requestedBy: string
  createdAt: string
  updatedAt: string
  transcriptId?: string
  errorMessage?: string
}

export type CompressionProfile = 'LIGHT' | 'HIGH_QUALITY' | 'AUDIO_ONLY'

export type CompressionJobStatus =
  | 'Na fila'
  | 'Em processamento'
  | 'Concluído'
  | 'Falhou'
  | 'Cancelado'

export interface CompressionJob {
  id: string
  institutionId: string
  sourceMediaId: string
  sourceTitle: string
  sourceFileName: string
  profile: CompressionProfile
  profileLabel: string
  originalSizeBytes: number
  compressedSizeBytes?: number
  outputMediaId?: string
  outputFileName?: string
  status: CompressionJobStatus
  progressPercent: number
  requestedBy: string
  createdAt: string
  updatedAt: string
  errorMessage?: string
}

export type Store = {
  institutions: Institution[]
  users: User[]
  documents: DocumentItem[]
  templates: Template[]
  audits: Audit[]
  media: MediaItem[]
  transcripts: TranscriptItem[]
  transcriptionJobs: TranscriptionJob[]
  compressionJobs: CompressionJob[]
}

export type CreateUserWithPasswordInput = {
  id?: string
  institutionId: string
  name: string
  email: string
  password?: string
  role: Role
  status: User['status']
}
