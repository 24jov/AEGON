import { GitPullRequest, History, Home, Radar, ScanSearch, type LucideIcon } from "lucide-react";

export interface NavItem {
  path: string;
  label: string;
  icon: LucideIcon;
}

export const navItems: NavItem[] = [
  { path: "/", label: "Home", icon: Home },
  { path: "/review", label: "Review", icon: GitPullRequest },
  { path: "/triage", label: "Triage", icon: ScanSearch },
  { path: "/alerts", label: "Alerts", icon: Radar },
  { path: "/audit", label: "History", icon: History },
];
