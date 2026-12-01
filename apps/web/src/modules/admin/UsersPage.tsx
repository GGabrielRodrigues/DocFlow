import { FormEvent, useState } from "react"
import { Icon } from "@/components/Icon"
import {
  Badge,
  Button,
  DataTable,
  EmptyState,
  Field,
  Modal,
  PageHeader,
  SelectField,
  Stat,
} from "@/components/ui"
import { initials } from "@/lib/formatters"
import type { CreateUserWithPasswordInput, Role, User } from "@/lib/types"

export interface UsersPageProps {
  users: User[]
  currentUser: User
  save: (user: CreateUserWithPasswordInput) => void
}

function isLastActiveAdmin(target: User, allUsers: User[]): boolean {
  if (
    target.role !== "Administrador da instituição" ||
    target.status !== "Ativo"
  ) {
    return false
  }
  const activeAdmins = allUsers.filter(
    (item) =>
      item.institutionId === target.institutionId &&
      item.role === "Administrador da instituição" &&
      item.status === "Ativo",
  )
  return activeAdmins.length <= 1
}

export function UsersPage({ users, currentUser, save }: UsersPageProps) {
  const [query, setQuery] = useState("")
  const [roleFilter, setRoleFilter] = useState<"Todos os perfis" | Role>(
    "Todos os perfis",
  )
  const [statusFilter, setStatusFilter] = useState<"Todos" | User["status"]>(
    "Todos",
  )
  const [modal, setModal] = useState<User | "new" | null>(null)
  const [statusTarget, setStatusTarget] = useState<User | null>(null)
  const [pageError, setPageError] = useState("")

  const activeUsersCount = users.filter((u) => u.status === "Ativo").length
  const activeAdminsCount = users.filter(
    (u) => u.role === "Administrador da instituição" && u.status === "Ativo",
  ).length
  const inactiveUsersCount = users.filter((u) => u.status === "Inativo").length

  const visible = users.filter((user) => {
    const normalizedQuery = query.trim().toLowerCase()
    const matchesQuery =
      !normalizedQuery ||
      user.name.toLowerCase().includes(normalizedQuery) ||
      user.email.toLowerCase().includes(normalizedQuery)
    const matchesRole =
      roleFilter === "Todos os perfis" || user.role === roleFilter
    const matchesStatus =
      statusFilter === "Todos" || user.status === statusFilter
    return matchesQuery && matchesRole && matchesStatus
  })

  const handleRequestToggleStatus = (target: User) => {
    setPageError("")
    if (target.status === "Ativo" && isLastActiveAdmin(target, users)) {
      setPageError(
        "Não é possível inativar o último Administrador ativo da instituição (RN-02).",
      )
      return
    }
    setStatusTarget(target)
  }

  const confirmToggleStatus = () => {
    if (!statusTarget) return
    const nextStatus: User["status"] =
      statusTarget.status === "Ativo" ? "Inativo" : "Ativo"
    save({
      id: statusTarget.id,
      institutionId: statusTarget.institutionId,
      name: statusTarget.name,
      email: statusTarget.email,
      role: statusTarget.role,
      status: nextStatus,
    })
    setStatusTarget(null)
  }

  return (
    <>
      <PageHeader
        eyebrow="FUNCIONÁRIOS (RF-03)"
        title="Equipe da instituição"
        description="Gerencie usuários, defina perfis de acesso (Administrador / Funcionário) e controle o status das contas vinculadas à instituição."
        action={
          <Button icon="plus" onClick={() => setModal("new")}>
            Novo funcionário
          </Button>
        }
      />

      <section className="stats" aria-label="Resumo da equipe">
        <Stat
          label="Usuários ativos"
          value={activeUsersCount}
          note="Com acesso liberado à plataforma"
          icon="users"
        />
        <Stat
          label="Administradores ativos"
          value={activeAdminsCount}
          note="Mínimo obrigatório de 1 ativo (RN-02)"
          icon="shield"
          accent="green"
        />
        <Stat
          label="Contas inativas"
          value={inactiveUsersCount}
          note="Sem login, autoria preservada (RN-04)"
          icon="history"
        />
        <Stat
          label="Total na instituição"
          value={users.length}
          note="Isolamento multi-tenant ativo (RN-01)"
          icon="building"
        />
      </section>

      <section className="panel">
        {pageError && (
          <div style={{ padding: "14px 20px 0" }}>
            <div className="form-alert" role="alert">
              {pageError}
            </div>
          </div>
        )}

        <div className="toolbar">
          <div className="toolbar__controls">
            <label className="search">
              <Icon name="search" size={17} />
              <input
                aria-label="Buscar usuários por nome ou e-mail"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Buscar por nome ou e-mail..."
              />
            </label>
            <span className="select-wrap">
              <select
                aria-label="Filtrar usuários por perfil"
                className="input toolbar__select"
                value={roleFilter}
                onChange={(event) =>
                  setRoleFilter(event.target.value as "Todos os perfis" | Role)
                }
              >
                <option value="Todos os perfis">Todos os perfis</option>
                <option value="Administrador da instituição">
                  Administrador da instituição
                </option>
                <option value="Funcionário">Funcionário</option>
              </select>
              <Icon name="chevron" size={14} />
            </span>
          </div>

          <div
            className="filter-tabs"
            role="group"
            aria-label="Filtrar usuários por status"
          >
            {(["Todos", "Ativo", "Inativo"] as const).map((item) => (
              <button
                type="button"
                key={item}
                className={statusFilter === item ? "active" : ""}
                aria-pressed={statusFilter === item}
                onClick={() => setStatusFilter(item)}
              >
                {item}
              </button>
            ))}
          </div>
        </div>

        <DataTable
          caption="Equipe e funcionários vinculados à instituição"
          headers={["Usuário", "Perfil", "Status", "Conta", "Ações"]}
          hasRows={visible.length > 0}
          emptyState={
            <EmptyState
              icon="users"
              title="Nenhum usuário encontrado"
              description="Ajuste os filtros ou cadastre um novo funcionário vinculado a esta instituição."
              action={
                <Button icon="plus" onClick={() => setModal("new")}>
                  Cadastrar funcionário
                </Button>
              }
            />
          }
        >
          {visible.map((user) => {
            const isSelf = user.id === currentUser.id
            const lastAdmin = isLastActiveAdmin(user, users)

            return (
              <tr key={user.id}>
                <td>
                  <div className="person-cell">
                    <span className="avatar avatar--small" aria-hidden="true">
                      {initials(user.name)}
                    </span>
                    <span>
                      <strong>
                        {user.name}
                        {isSelf && " (Você)"}
                      </strong>
                      <small>{user.email}</small>
                    </span>
                  </div>
                </td>
                <td>{user.role}</td>
                <td>
                  <Badge status={user.status} />
                </td>
                <td>
                  {lastAdmin
                    ? "Último admin ativo (RN-02)"
                    : "Credencial protegida"}
                </td>
                <td>
                  <div className="media-actions">
                    <button
                      type="button"
                      className="icon-button"
                      onClick={() => {
                        setPageError("")
                        setModal(user)
                      }}
                      aria-label={`Editar funcionário ${user.name}`}
                      title="Editar usuário"
                    >
                      <Icon name="edit" size={17} />
                    </button>
                    <button
                      type="button"
                      className={`icon-button ${
                        user.status === "Ativo" ? "icon-button--danger" : ""
                      }`.trim()}
                      onClick={() => handleRequestToggleStatus(user)}
                      aria-label={
                        user.status === "Ativo"
                          ? `Inativar ${user.name}`
                          : `Reativar ${user.name}`
                      }
                      title={
                        user.status === "Ativo"
                          ? "Inativar conta"
                          : "Reativar conta"
                      }
                    >
                      <Icon
                        name={user.status === "Ativo" ? "close" : "check"}
                        size={16}
                      />
                    </button>
                  </div>
                </td>
              </tr>
            )
          })}
        </DataTable>
      </section>

      {modal && (
        <UserModal
          user={modal === "new" ? undefined : modal}
          allUsers={users}
          institutionId={currentUser.institutionId}
          close={() => setModal(null)}
          submit={(user) => {
            save(user)
            setModal(null)
          }}
        />
      )}

      {statusTarget && (
        <Modal
          eyebrow="STATUS DA CONTA (RN-04)"
          title={
            statusTarget.status === "Ativo"
              ? `Inativar "${statusTarget.name}"?`
              : `Reativar "${statusTarget.name}"?`
          }
          description={
            statusTarget.status === "Ativo"
              ? "Usuários inativos não conseguem autenticar, mas todos os documentos, transcrições e registros de autoria permanecem preservados (RN-04)."
              : "A conta voltará a ter acesso imediato aos módulos permitidos pelo seu perfil."
          }
          onClose={() => setStatusTarget(null)}
        >
          <div className="form-actions">
            <Button variant="secondary" onClick={() => setStatusTarget(null)}>
              Cancelar
            </Button>
            <Button
              variant={statusTarget.status === "Ativo" ? "danger" : "primary"}
              onClick={confirmToggleStatus}
            >
              {statusTarget.status === "Ativo"
                ? "Confirmar inativação"
                : "Confirmar reativação"}
            </Button>
          </div>
        </Modal>
      )}
    </>
  )
}

interface UserModalProps {
  user?: User
  allUsers: User[]
  institutionId: string
  close: () => void
  submit: (user: CreateUserWithPasswordInput) => void
}

function UserModal({
  user,
  allUsers,
  institutionId,
  close,
  submit,
}: UserModalProps) {
  const [form, setForm] = useState({
    name: user?.name || "",
    email: user?.email || "",
    password: "",
    role: user?.role || "Funcionário" as Role,
    status: user?.status || "Ativo" as User["status"],
  })
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState("")

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    const next: Record<string, string> = {}
    setFormError("")

    if (!form.name.trim()) next.name = "Informe o nome."
    if (!/\S+@\S+\.\S+/.test(form.email))
      next.email = "Informe um e-mail válido."
    if (
      allUsers.some(
        (item) =>
          item.id !== user?.id &&
          item.email.toLowerCase() === form.email.toLowerCase(),
      )
    ) {
      next.email = "Este e-mail já está cadastrado nesta instituição."
    }
    if (!user && form.password.length < 6) {
      next.password = "Use pelo menos 6 caracteres."
    } else if (user && form.password && form.password.length < 6) {
      next.password = "Use pelo menos 6 caracteres."
    }

    if (
      user &&
      isLastActiveAdmin(user, allUsers) &&
      (form.role !== "Administrador da instituição" || form.status !== "Ativo")
    ) {
      setFormError(
        "A instituição deve manter ao menos um Administrador ativo (RN-02).",
      )
      return
    }

    setErrors(next)
    if (Object.keys(next).length) return
    submit({
      id: user?.id || crypto.randomUUID(),
      institutionId,
      name: form.name.trim(),
      email: form.email.trim(),
      password: form.password || undefined,
      role: form.role,
      status: form.status,
    })
  }

  return (
    <Modal
      eyebrow="EQUIPE (RF-03)"
      title={user ? "Editar funcionário" : "Novo funcionário"}
      description="A conta será vinculada automaticamente à instituição ativa."
      onClose={close}
    >
      <form className="form-stack" onSubmit={handleSubmit}>
        {formError && (
          <div className="form-alert" role="alert">
            {formError}
          </div>
        )}
        <Field
          label="Nome completo"
          value={form.name}
          onChange={(event) => setForm({ ...form, name: event.target.value })}
          error={errors.name}
        />
        <Field
          label="E-mail"
          type="email"
          value={form.email}
          onChange={(event) => setForm({ ...form, email: event.target.value })}
          error={errors.email}
        />
        <Field
          label={
            user ? "Nova senha (deixe em branco para manter)" : "Senha inicial"
          }
          optional={Boolean(user)}
          type="password"
          value={form.password}
          onChange={(event) =>
            setForm({ ...form, password: event.target.value })
          }
          error={errors.password}
        />
        <div className="form-grid">
          <SelectField
            label="Perfil de acesso"
            value={form.role}
            onChange={(event) => {
              setForm({ ...form, role: event.target.value as Role })
              setFormError("")
            }}
          >
            <option>Funcionário</option>
            <option>Administrador da instituição</option>
          </SelectField>
          <SelectField
            label="Status da conta"
            value={form.status}
            onChange={(event) => {
              setForm({
                ...form,
                status: event.target.value as User["status"],
              })
              setFormError("")
            }}
          >
            <option>Ativo</option>
            <option>Inativo</option>
          </SelectField>
        </div>
        <div className="form-actions">
          <Button variant="secondary" onClick={close}>
            Cancelar
          </Button>
          <Button type="submit">
            {user ? "Salvar alterações" : "Cadastrar funcionário"}
          </Button>
        </div>
      </form>
    </Modal>
  )
}
