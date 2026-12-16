import { Outlet } from "react-router-dom";
import { DeepSeekKeyModal } from "./DeepSeekKeyModal";
import { Header } from "./Header";
import { ToastStack } from "./ToastStack";

export function AppShell() {
  return (
    <div className="app-shell">
      <Header />
      <main className="site-main">
        <Outlet />
      </main>
      <footer className="site-footer">
        <span>© {new Date().getFullYear()} AEGON</span>
        <a href="https://github.com/24jov" target="_blank" rel="noreferrer">made by 24Jov</a>
      </footer>
      <DeepSeekKeyModal />
      <ToastStack />
    </div>
  );
}
