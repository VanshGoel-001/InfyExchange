import { NavLink, useNavigate } from "react-router-dom";
import * as I from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Avatar } from "./Ui";
import { ROLES, formatDate, labelOf } from "../utils/labels";

export function Sidebar() {
  const { user, logout } = useAuth(),
    nav = useNavigate();
  const navLinks = [
    [I.Home, "Home", "/"],
    [I.UserRound, "My profile", "/profile"],
    [I.ClipboardList, "My listings", "/my-listings"],
    [I.Megaphone, "My needs", "/my-needs"],
    [I.MessageSquare, "Enquiries", "/activity"],
  ];
  if (user?.is_admin) navLinks.push([I.ShieldCheck, "Admin", "/admin"]);
  return (
    <aside className="side">
      <Avatar src={user?.avatar_url} name={user?.name} className="profile-pic" />
      <b>{user?.name}</b>
      <small>
        {labelOf(ROLES, user?.role)}
        {user?.is_admin ? " · Admin" : ""}
        {user?.joining_date ? ` · Joined ${formatDate(user.joining_date)}` : ""}
      </small>
      {navLinks.map(([X, n, to]) => (
        <NavLink to={to} key={n}>
          <X />
          {n}
        </NavLink>
      ))}
      <button
        className="logout"
        onClick={() => {
          logout();
          nav("/");
        }}
      >
        <I.LogOut />
        Logout
      </button>
    </aside>
  );
}
// Signed-in pages that still use the side menu. The top bar now comes from the app shell.
export function AccountLayout({ children }) {
  return (
    <div className="app-layout">
      <Sidebar />
      <main className="dashboard">{children}</main>
    </div>
  );
}
