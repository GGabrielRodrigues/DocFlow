import { FormEvent, useState } from "react"
import { Icon } from "@/components/Icon"
import { Brand, Button, Field, SelectField, SkipLink } from "@/components/ui"
import { ApiProblemError } from "@/lib/http-client"
import type { PasswordResetRequestResult } from "@/lib/mock-api"
import type {
  AuthView,
  CreateUserWithPasswordInput,
  Institution,
  Store,
} from "@/lib/types"

export type LoginAttemptOutcome = boolean | "inactive_user" | "rate_limited"

type MaybePromise<T> = T | Promise<T>

/** Senha mínima exigida pela API (BE-04/BE-05). */
export const MIN_PASSWORD_LENGTH = 8

/** Mensagem legível de um erro da API, com o request_id para suporte. */
export function describeError(error: unknown, fallback: string): string {
  if (error instanceof ApiProblemError) {
    const message = error.detail || error.title || fallback
    return error.requestId ? `${message} (código: ${error.requestId})` : message
  }
  return error instanceof Error && error.message ? error.message : fallback
}

export interface AuthFlowProps {
  view: AuthView
  setView: (view: AuthView) => void
  store: Store
  login: (email: string, password: string) => MaybePromise<LoginAttemptOutcome>
  /** Acesso de demonstração; ausente quando a aplicação usa a API real. */
  demoLogin?: () => void
  pendingInstitutionId: string | null
  /** Nome da instituição em cadastro (etapa 2) quando ela ainda não existe no store. */
  pendingInstitutionName?: string
  onInstitutionCreated: (institution: Institution) => void
  onAdminCreated: (user: CreateUserWithPasswordInput) => MaybePromise<void>
  onRequestPasswordReset?: (
    email: string,
  ) => MaybePromise<PasswordResetRequestResult>
  onResetPassword?: (
    token: string,
    newPassword: string,
  ) => MaybePromise<boolean>
  /** Token recebido pelo link do e-mail (`/reset-password?token=`). */
  initialResetToken?: string
  /** Texto de rodapé do painel de apresentação. */
  legalNotice?: string
}

export function AuthFlow({
  view,
  setView,
  store,
  login,
  demoLogin,
  pendingInstitutionId,
  pendingInstitutionName,
  onInstitutionCreated,
  onAdminCreated,
  onRequestPasswordReset,
  onResetPassword,
  initialResetToken = "",
  legalNotice = "Ambiente de demonstração · Dados em memória (sem senhas armazenadas)",
}: AuthFlowProps) {
  const [recoveryTokenHint, setRecoveryTokenHint] = useState(initialResetToken)

  return (
    <div className="auth">
      <SkipLink targetId="main-content" />
      <section className="auth__story" aria-label="Apresentação do DocFlow">
        <Brand light />
        <div className="auth__story-content">
          <span className="eyebrow eyebrow--light">
            <Icon name="spark" size={15} />
            Gestão pública mais simples
          </span>
          <h1>
            Documentos administrativos, <em>sem complicação.</em>
          </h1>
          <p>
            Crie, valide e acompanhe documentos institucionais em um só lugar,
            com rastreabilidade em cada etapa.
          </p>
          <div className="auth__features">
            <span>
              <Icon name="check" size={15} />
              Fluxos organizados
            </span>
            <span>
              <Icon name="check" size={15} />
              Auditoria completa
            </span>
            <span>
              <Icon name="check" size={15} />
              Dados por instituição
            </span>
          </div>
        </div>
        <small className="auth__legal">{legalNotice}</small>
      </section>
      <main id="main-content" className="auth__panel" tabIndex={-1}>
        <div className="auth__mobile-brand">
          <Brand />
        </div>
        {view === "welcome" && (
          <Welcome setView={setView} demoLogin={demoLogin} />
        )}
        {view === "login" && (
          <Login setView={setView} login={login} demoLogin={demoLogin} />
        )}
        {view === "forgot-password" && (
          <ForgotPassword
            setView={setView}
            onRequestPasswordReset={onRequestPasswordReset}
            onTokenIssued={(token) => setRecoveryTokenHint(token)}
          />
        )}
        {view === "reset-password" && (
          <ResetPassword
            setView={setView}
            initialToken={recoveryTokenHint}
            onResetPassword={onResetPassword}
          />
        )}
        {view === "institution" && (
          <InstitutionSignup
            store={store}
            setView={setView}
            submit={onInstitutionCreated}
          />
        )}
        {view === "first-user" && pendingInstitutionId && (
          <FirstUserSignup
            store={store}
            institutionId={pendingInstitutionId}
            institutionName={pendingInstitutionName}
            submit={onAdminCreated}
          />
        )}
      </main>
    </div>
  )
}

interface WelcomeProps {
  setView: (view: AuthView) => void
  demoLogin?: () => void
}

function Welcome({ setView, demoLogin }: WelcomeProps) {
  return (
    <div className="auth-card">
      <span className="eyebrow">BEM-VINDO AO DOCFLOW</span>
      <h2>Como deseja começar?</h2>
      <p className="muted">
        Acesse sua conta ou cadastre sua instituição para organizar os processos
        administrativos.
      </p>
      <div className="choice-list">
        <button
          type="button"
          className="choice-card choice-card--primary"
          onClick={() => setView("login")}
        >
          <span className="choice-card__icon" aria-hidden="true">
            <Icon name="arrow" />
          </span>
          <span>
            <strong>Entrar na minha conta</strong>
            <small>Acesse documentos e tarefas da sua instituição</small>
          </span>
          <Icon name="chevron" />
        </button>
        <button
          type="button"
          className="choice-card"
          onClick={() => setView("institution")}
        >
          <span className="choice-card__icon" aria-hidden="true">
            <Icon name="building" />
          </span>
          <span>
            <strong>Cadastrar uma instituição</strong>
            <small>Crie um novo espaço para sua equipe</small>
          </span>
          <Icon name="chevron" />
        </button>
      </div>
      {demoLogin && <DemoAccess onClick={demoLogin} />}
    </div>
  )
}

interface DemoAccessProps {
  onClick: () => void
}

function DemoAccess({ onClick }: DemoAccessProps) {
  return (
    <div className="demo-box">
      <span className="demo-box__icon" aria-hidden="true">
        <Icon name="spark" size={18} />
      </span>
      <span>
        <strong>Quer conhecer antes?</strong>
        <small>Explore o sistema com dados fictícios.</small>
      </span>
      <Button variant="secondary" onClick={onClick}>
        Acessar demonstração
      </Button>
    </div>
  )
}

interface LoginProps {
  setView: (view: AuthView) => void
  login: (email: string, password: string) => MaybePromise<LoginAttemptOutcome>
  demoLogin?: () => void
}

function Login({ setView, login, demoLogin }: LoginProps) {
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const [submitting, setSubmitting] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (submitting) return
    setSubmitting(true)
    let result: LoginAttemptOutcome
    try {
      result = await login(email, password)
    } catch (loginError) {
      setError(
        describeError(loginError, "Não foi possível entrar. Tente novamente."),
      )
      return
    } finally {
      setSubmitting(false)
    }
    if (result === "rate_limited") {
      setError(
        "Muitas tentativas de login. Aguarde alguns minutos e tente novamente.",
      )
      return
    }
    if (result === "inactive_user") {
      setError(
        "Sua conta está inativa. Contate o administrador da instituição.",
      )
      return
    }
    if (!result) {
      setError(
        "E-mail ou senha inválidos. Verifique os dados e tente novamente.",
      )
    }
  }

  return (
    <div className="auth-card">
      <button
        type="button"
        className="back-link"
        onClick={() => setView("welcome")}
      >
        ← Voltar
      </button>
      <span className="eyebrow">ACESSO À CONTA</span>
      <h2>Entre para continuar</h2>
      <p className="muted">Use as credenciais vinculadas à sua instituição.</p>
      <form className="form-stack" onSubmit={submit}>
        {error && (
          <div className="form-alert" role="alert">
            {error}
          </div>
        )}
        <Field
          label="E-mail"
          type="email"
          placeholder="voce@instituicao.org"
          value={email}
          onChange={(event) => {
            setEmail(event.target.value)
            setError("")
          }}
          required
        />
        <Field
          label="Senha"
          type="password"
          placeholder="Digite sua senha"
          value={password}
          onChange={(event) => {
            setPassword(event.target.value)
            setError("")
          }}
          required
        />
        <div
          style={{
            display: "flex",
            justifyContent: "flex-end",
            marginTop: "-4px",
          }}
        >
          <button
            type="button"
            className="text-link"
            onClick={() => setView("forgot-password")}
          >
            Esqueci minha senha
          </button>
        </div>
        <Button
          type="submit"
          className="button--full"
          icon="arrow"
          disabled={submitting}
        >
          {submitting ? "Entrando..." : "Entrar"}
        </Button>
      </form>
      <p className="auth-switch">
        Ainda não tem uma conta?{" "}
        <button type="button" onClick={() => setView("institution")}>
          Cadastre sua instituição
        </button>
      </p>
      {demoLogin && <DemoAccess onClick={demoLogin} />}
    </div>
  )
}

interface ForgotPasswordProps {
  setView: (view: AuthView) => void
  onRequestPasswordReset?: (
    email: string,
  ) => MaybePromise<PasswordResetRequestResult>
  onTokenIssued: (token: string) => void
}

function ForgotPassword({
  setView,
  onRequestPasswordReset,
  onTokenIssued,
}: ForgotPasswordProps) {
  const [email, setEmail] = useState("")
  const [error, setError] = useState("")
  const [submitted, setSubmitted] = useState(false)
  const [issuedToken, setIssuedToken] = useState("")

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!/\S+@\S+\.\S+/.test(email.trim())) {
      setError("Informe um e-mail institucional válido.")
      return
    }
    let result: PasswordResetRequestResult
    try {
      result = onRequestPasswordReset
        ? await onRequestPasswordReset(email.trim())
        : { sent: true }
    } catch (requestError) {
      setError(
        describeError(
          requestError,
          "Não foi possível solicitar a recuperação. Tente novamente.",
        ),
      )
      return
    }
    const token = result.demoToken ?? ""
    setIssuedToken(token)
    onTokenIssued(token)
    setSubmitted(true)
  }

  return (
    <div className="auth-card">
      <button
        type="button"
        className="back-link"
        onClick={() => setView("login")}
      >
        ← Voltar para o login
      </button>
      <span className="eyebrow">RECUPERAÇÃO DE ACESSO</span>
      <h2>Esqueceu sua senha?</h2>
      <p className="muted">
        Informe seu e-mail institucional para receber um código de uso único de
        redefinição de senha.
      </p>
      {!submitted ? (
        <form className="form-stack" onSubmit={handleSubmit}>
          <Field
            label="E-mail institucional"
            type="email"
            placeholder="voce@instituicao.org"
            value={email}
            onChange={(event) => {
              setEmail(event.target.value)
              setError("")
            }}
            error={error}
            required
          />
          <Button type="submit" className="button--full" icon="arrow">
            Enviar instruções de recuperação
          </Button>
        </form>
      ) : (
        <div className="form-stack" role="status" aria-live="polite">
          <div className="role-note">
            <Icon name="check" size={20} />
            <span>
              <strong>Solicitação processada</strong>
              <small>
                Se o e-mail <strong>{email}</strong> pertencer a uma conta
                ativa, um código de uso único foi enviado.
              </small>
              {issuedToken && (
                <small style={{ display: "block", marginTop: "6px" }}>
                  Código de recuperação (demonstração):{" "}
                  <strong data-testid="recovery-demo-token">
                    {issuedToken}
                  </strong>
                </small>
              )}
            </span>
          </div>
          <Button
            className="button--full"
            icon="arrow"
            onClick={() => setView("reset-password")}
          >
            Redefinir senha agora
          </Button>
        </div>
      )}
      <p className="auth-switch">
        Já possui um código?{" "}
        <button type="button" onClick={() => setView("reset-password")}>
          Informar código e nova senha
        </button>
      </p>
    </div>
  )
}

interface ResetPasswordProps {
  setView: (view: AuthView) => void
  initialToken: string
  onResetPassword?: (
    token: string,
    newPassword: string,
  ) => MaybePromise<boolean>
}

function ResetPassword({
  setView,
  initialToken,
  onResetPassword,
}: ResetPasswordProps) {
  const [token, setToken] = useState(initialToken)
  const [password, setPassword] = useState("")
  const [confirm, setConfirm] = useState("")
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState("")

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (!token.trim()) {
      next.token = "Informe o código de recuperação."
    }
    if (password.length < MIN_PASSWORD_LENGTH) {
      next.password = `A nova senha deve ter pelo menos ${MIN_PASSWORD_LENGTH} caracteres.`
    }
    if (confirm !== password) {
      next.confirm = "A confirmação de senha não confere."
    }
    setErrors(next)
    setFormError("")
    if (Object.keys(next).length > 0) return

    let ok = false
    try {
      ok = onResetPassword
        ? await onResetPassword(token.trim(), password)
        : false
    } catch (resetError) {
      setFormError(
        describeError(resetError, "Não foi possível redefinir a senha."),
      )
      return
    }
    if (!ok) {
      setFormError(
        "Código de recuperação inválido, expirado ou já utilizado. Solicite um novo código.",
      )
      return
    }
    setView("login")
  }

  return (
    <div className="auth-card">
      <button
        type="button"
        className="back-link"
        onClick={() => setView("forgot-password")}
      >
        ← Voltar
      </button>
      <span className="eyebrow">REDEFINIR SENHA</span>
      <h2>Crie uma nova senha</h2>
      <p className="muted">
        Utilize o código de uso único recebido por e-mail para definir sua nova
        credencial.
      </p>
      <form className="form-stack" onSubmit={handleSubmit}>
        {formError && (
          <div className="form-alert" role="alert">
            {formError}
          </div>
        )}
        <Field
          label="Código de recuperação"
          placeholder="Ex.: RST-1A2B3C4D"
          value={token}
          onChange={(event) => {
            setToken(event.target.value)
            setFormError("")
          }}
          error={errors.token}
          required
        />
        <Field
          label="Nova senha"
          type="password"
          placeholder={`Mínimo de ${MIN_PASSWORD_LENGTH} caracteres`}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={errors.password}
          required
        />
        <Field
          label="Confirmar nova senha"
          type="password"
          placeholder="Repita a nova senha"
          value={confirm}
          onChange={(event) => setConfirm(event.target.value)}
          error={errors.confirm}
          required
        />
        <Button type="submit" className="button--full" icon="check">
          Salvar nova senha
        </Button>
      </form>
    </div>
  )
}

interface InstitutionSignupProps {
  store: Store
  setView: (view: AuthView) => void
  submit: (institution: Institution) => void
}

function InstitutionSignup({ store, setView, submit }: InstitutionSignupProps) {
  const [form, setForm] = useState({
    name: "",
    type: "Escola" as Institution["type"],
    cnpj: "",
    email: "",
    phone: "",
    address: "",
  })
  const [errors, setErrors] = useState<Record<string, string>>({})

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    const next: Record<string, string> = {}
    if (!form.name.trim()) next.name = "Informe o nome da instituição."
    if (!form.email.trim()) next.email = "Informe o e-mail institucional."
    else if (!/\S+@\S+\.\S+/.test(form.email))
      next.email = "Informe um e-mail válido."
    if (
      store.institutions.some(
        (item) => item.email.toLowerCase() === form.email.toLowerCase(),
      )
    ) {
      next.email = "Já existe uma instituição com este e-mail."
    }

    const cnpjDigits = form.cnpj.replace(/\D/g, "")
    if (!form.cnpj.trim()) {
      next.cnpj = "Informe o CNPJ da instituição."
    } else {
      if (cnpjDigits.length !== 14) {
        next.cnpj = "Informe um CNPJ válido com 14 dígitos."
      } else if (
        store.institutions.some(
          (item) => item.cnpj.replace(/\D/g, "") === cnpjDigits,
        )
      ) {
        next.cnpj = "Já existe uma instituição cadastrada com este CNPJ."
      }
    }

    setErrors(next)
    if (Object.keys(next).length) return
    submit({
      id: crypto.randomUUID(),
      ...form,
      name: form.name.trim(),
      email: form.email.trim(),
    })
  }

  return (
    <div className="auth-card auth-card--wide">
      <button
        type="button"
        className="back-link"
        onClick={() => setView("welcome")}
      >
        ← Voltar
      </button>
      <div className="step" aria-label="Etapa 1 de 2: Instituição">
        <span className="step__active">1</span>
        <i aria-hidden="true" />
        <span>2</span>
        <small>Instituição</small>
        <small>Administrador</small>
      </div>
      <span className="eyebrow">NOVA INSTITUIÇÃO</span>
      <h2>Conte sobre sua instituição</h2>
      <p className="muted">
        Estes dados identificam o espaço de trabalho da sua equipe.
      </p>
      <form className="form-grid" onSubmit={handleSubmit}>
        <div className="field--span">
          <Field
            label="Nome da instituição"
            placeholder="Ex.: Escola Municipal Horizonte"
            value={form.name}
            onChange={(event) => setForm({ ...form, name: event.target.value })}
            error={errors.name}
          />
        </div>
        <SelectField
          label="Tipo de instituição"
          value={form.type}
          onChange={(event) =>
            setForm({
              ...form,
              type: event.target.value as Institution["type"],
            })
          }
        >
          <option>Escola</option>
          <option>Outra instituição</option>
        </SelectField>
        <Field
          label="CNPJ"
          placeholder="00.000.000/0000-00"
          value={form.cnpj}
          onChange={(event) => setForm({ ...form, cnpj: event.target.value })}
          error={errors.cnpj}
        />
        <Field
          label="E-mail institucional"
          type="email"
          placeholder="contato@instituicao.org"
          value={form.email}
          onChange={(event) => setForm({ ...form, email: event.target.value })}
          error={errors.email}
        />
        <Field
          label="Telefone"
          optional
          placeholder="(00) 0000-0000"
          value={form.phone}
          onChange={(event) => setForm({ ...form, phone: event.target.value })}
        />
        <div className="field--span">
          <Field
            label="Endereço"
            optional
            placeholder="Rua, número, bairro, cidade e estado"
            value={form.address}
            onChange={(event) =>
              setForm({ ...form, address: event.target.value })
            }
          />
        </div>
        <div className="form-actions field--span">
          <Button variant="secondary" onClick={() => setView("welcome")}>
            Cancelar
          </Button>
          <Button type="submit" icon="arrow">
            Continuar
          </Button>
        </div>
      </form>
    </div>
  )
}

interface FirstUserSignupProps {
  store: Store
  institutionId: string
  institutionName?: string
  submit: (user: CreateUserWithPasswordInput) => MaybePromise<void>
}

function FirstUserSignup({
  store,
  institutionId,
  institutionName,
  submit,
}: FirstUserSignupProps) {
  const institution = store.institutions.find(
    (item) => item.id === institutionId,
  )
  const displayName = institution?.name ?? institutionName
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState("")
  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    confirm: "",
  })
  const [errors, setErrors] = useState<Record<string, string>>({})

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (submitting) return
    const next: Record<string, string> = {}
    if (!form.name.trim()) next.name = "Informe seu nome completo."
    if (!/\S+@\S+\.\S+/.test(form.email))
      next.email = "Informe um e-mail válido."
    if (
      store.users.some(
        (item) =>
          item.institutionId === institutionId &&
          item.email.toLowerCase() === form.email.toLowerCase(),
      )
    ) {
      next.email = "Este e-mail já está em uso."
    }
    if (form.password.length < MIN_PASSWORD_LENGTH)
      next.password = `Use pelo menos ${MIN_PASSWORD_LENGTH} caracteres.`
    if (form.confirm !== form.password)
      next.confirm = "As senhas não coincidem."
    setErrors(next)
    setFormError("")
    if (Object.keys(next).length) return
    setSubmitting(true)
    try {
      await submit({
        id: crypto.randomUUID(),
        institutionId,
        name: form.name.trim(),
        email: form.email.trim(),
        password: form.password,
        role: "Administrador da instituição",
        status: "Ativo",
      })
    } catch (submitError) {
      setFormError(
        describeError(
          submitError,
          "Não foi possível concluir o cadastro. Tente novamente.",
        ),
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-card auth-card--wide">
      <div className="step" aria-label="Etapa 2 de 2: Administrador">
        <span>✓</span>
        <i aria-hidden="true" />
        <span className="step__active">2</span>
        <small>Instituição</small>
        <small>Administrador</small>
      </div>
      <span className="eyebrow">PRIMEIRO ACESSO</span>
      <h2>Crie sua conta de administrador</h2>
      <p className="muted">
        Você será responsável por gerenciar <strong>{displayName}</strong> e a
        equipe vinculada.
      </p>
      <form className="form-grid" onSubmit={handleSubmit}>
        {formError && (
          <div className="form-alert field--span" role="alert">
            {formError}
          </div>
        )}
        <div className="field--span">
          <Field
            label="Nome completo"
            placeholder="Seu nome e sobrenome"
            value={form.name}
            onChange={(event) => setForm({ ...form, name: event.target.value })}
            error={errors.name}
          />
        </div>
        <div className="field--span">
          <Field
            label="E-mail de acesso"
            type="email"
            placeholder="voce@instituicao.org"
            value={form.email}
            onChange={(event) =>
              setForm({ ...form, email: event.target.value })
            }
            error={errors.email}
          />
        </div>
        <Field
          label="Senha"
          type="password"
          placeholder={`Mínimo de ${MIN_PASSWORD_LENGTH} caracteres`}
          value={form.password}
          onChange={(event) =>
            setForm({ ...form, password: event.target.value })
          }
          error={errors.password}
        />
        <Field
          label="Confirme a senha"
          type="password"
          placeholder="Digite novamente"
          value={form.confirm}
          onChange={(event) =>
            setForm({ ...form, confirm: event.target.value })
          }
          error={errors.confirm}
        />
        <div className="role-note field--span">
          <Icon name="shield" size={20} />
          <span>
            <strong>Administrador da instituição</strong>
            <small>Este perfil poderá gerenciar dados e funcionários.</small>
          </span>
        </div>
        <div className="form-actions field--span">
          <Button type="submit" icon="arrow" disabled={submitting}>
            {submitting ? "Criando conta..." : "Criar conta e acessar"}
          </Button>
        </div>
      </form>
    </div>
  )
}
