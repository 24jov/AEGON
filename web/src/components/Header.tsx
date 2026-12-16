import { useEffect, useState } from "react";
import { KeyRound, Menu, X } from "lucide-react";
import { NavLink, Link, useLocation } from "react-router-dom";
import { useApp } from "../state/AppContext";
import { AegonMark } from "./Logo";
import { navItems } from "./navItems";

export function Header() {
  const { settings, openKeyModal } = useApp();
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  return (
    <header className="site-header">
      <div className="header-inner">
        <Link to="/" className="brand" aria-label="AEGON home">
          <AegonMark size={22} />
          <span>AEGON</span>
        </Link>

        <nav className={`site-nav ${menuOpen ? "is-open" : ""}`} aria-label="Main">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.path === "/"}
                className={({ isActive }) => `nav-link ${isActive ? "is-active" : ""}`}
                onClick={() => setMenuOpen(false)}
              >
                <Icon size={15} strokeWidth={1.7} />
                {item.label}
              </NavLink>
            );
          })}
        </nav>

        <div className="header-actions">
          <button
            type="button"
            className={`key-button ${settings.deepseekApiKey ? "has-key" : ""}`}
            onClick={openKeyModal}
          >
            <KeyRound size={14} />
            <span>Add your DeepSeek API key</span>
          </button>
          <button
            type="button"
            className="nav-toggle"
            aria-label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
          >
            {menuOpen ? <X size={19} /> : <Menu size={19} />}
          </button>
        </div>
      </div>
    </header>
  );
}
