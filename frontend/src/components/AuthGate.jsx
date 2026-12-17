import { useEffect, useState } from "react";
import { authApi, getAccessToken, setTokens, UNAUTHORIZED_EVENT } from "../api.js";

export default function AuthGate({ children }) {
  const [authenticated, setAuthenticated] = useState(() => Boolean(getAccessToken()));
  const [register, setRegister] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  useEffect(() => {
    const sync = () => setAuthenticated(Boolean(getAccessToken()));
    window.addEventListener(UNAUTHORIZED_EVENT, sync);
    return () => {
      window.removeEventListener(UNAUTHORIZED_EVENT, sync);
    };
  }, []);

  async function submit(event) {
    event.preventDefault();
    if (pending) return;
    const body = Object.fromEntries(new FormData(event.currentTarget));
    setPending(true);
    setError("");
    try {
      setTokens(await (register ? authApi.register(body) : authApi.login(body)));
      setAuthenticated(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setPending(false);
    }
  }

  if (authenticated) return <><button type="button" className="button" onClick={authApi.logout}>Выйти</button>{children}</>;

  return (
    <main className="panel" style={{ maxWidth: 390, margin: "4rem auto" }}>
      <h1>{register ? "Регистрация" : "Вход в FinTrack"}</h1>
      <form onSubmit={submit}>
        <label>Email<input type="email" autoComplete="email" name="email" required /></label>
        <label>Пароль<input type="password" autoComplete={register ? "new-password" : "current-password"} name="password" minLength={register ? 8 : 1} maxLength={72} required /></label>
        {register && <p>От 8 символов, заглавная и строчная буквы, цифра.</p>}
        {error && <p role="alert">{error}</p>}
        <button className="button primary" type="submit" disabled={pending}>{register ? "Создать аккаунт" : "Войти"}</button>
      </form>
      <button className="button" type="button" disabled={pending} onClick={() => { setRegister(!register); setError(""); }}>
        {register ? "У меня есть аккаунт" : "Зарегистрироваться"}
      </button>
    </main>
  );
}
