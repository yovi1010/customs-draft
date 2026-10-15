import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";
import { useT } from "../i18n/i18n";
import { Button } from "../ui/Button";
import { TextField } from "../ui/TextField";
import styles from "./LoginPage.module.css";
import { LoginError, useLogin, useMe } from "./useAuth";

export function LoginPage() {
  const t = useT();
  const me = useMe();
  const login = useLogin();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const from = (location.state as { from?: string } | null)?.from ?? "/";

  if (me.data) return <Navigate to={from} replace />;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    login.mutate({ username, password }, { onSuccess: () => navigate(from, { replace: true }) });
  };
  const error =
    login.error instanceof LoginError
      ? t(login.error.kind === "invalid" ? "login.error.invalid" : "login.error.unavailable")
      : undefined;

  return (
    <main className={styles.page}>
      <form className={styles.card} onSubmit={submit} noValidate>
        <h1 className={styles.title}>{t("app.name")}</h1>
        <p className={styles.subtitle}>{t("login.title")}</p>
        <TextField
          label={t("login.username")}
          name="username"
          autoComplete="username"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          required
        />
        <TextField
          label={t("login.password")}
          name="password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          error={error}
          required
        />
        <Button
          type="submit"
          variant="primary"
          disabled={login.isPending || !username || !password}
        >
          {t("login.submit")}
        </Button>
      </form>
    </main>
  );
}
