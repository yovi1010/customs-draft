import { Outlet, useNavigate } from "react-router";
import { useLogout } from "../auth/useAuth";
import { LOCALES } from "../format";
import { useLocale, useT } from "../i18n/i18n";
import { Button } from "../ui/Button";
import { TopBar } from "../ui/TopBar";
import styles from "./AppShell.module.css";

export function AppShell() {
  const t = useT();
  const { locale, setLocale } = useLocale();
  const logout = useLogout();
  const navigate = useNavigate();
  return (
    <div className={styles.shell}>
      <TopBar title={t("app.name")}>
        <div role="group" aria-label={t("app.language.label")} className={styles.languages}>
          {LOCALES.map((option) => (
            <Button
              key={option}
              size="sm"
              variant="ghost"
              aria-pressed={option === locale}
              onClick={() => setLocale(option)}
            >
              {t(`app.language.${option}`)}
            </Button>
          ))}
        </div>
        <Button
          size="sm"
          variant="ghost"
          onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login") })}
        >
          {t("app.signOut")}
        </Button>
      </TopBar>
      <div className={styles.content}>
        <Outlet />
      </div>
    </div>
  );
}
