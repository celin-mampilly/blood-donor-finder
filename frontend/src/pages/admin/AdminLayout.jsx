import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { clearSession } from "../../api/auth";
import { UserMenu } from "../../components/Menus";
import { Icon } from "../donor/components";
import { useSupportUnread } from "../supportApi";
import { useAlertCount } from "./adminApi";
import "../donor/donor.css";
import "../hospital/hospital.css";

const CRUMBS = {
  "/admin": "Hospitals",
  "/admin/analytics": "Supply and demand",
  "/admin/support": "Support inbox",
  "/admin/support": "Support inbox",
  "/admin/alerts": "Alerts",
};

export default function AdminLayout() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const unread = useSupportUnread();
  const alertCount = useAlertCount();

  function logout() {
    clearSession();
    navigate("/login");
  }

  const crumb = CRUMBS[pathname.replace(/\/$/, "")] ?? "Hospitals";

  return (
    <div className="dl">
      <aside className="dl__side">
        <Link to="/" className="dl__brand">
          <span className="dl__logo"><Icon name="drop" size={16} /></span>
          <span>
            <strong>Blood Donor</strong>
            <small>FINDER</small>
          </span>
        </Link>

        <p className="dl__label">Admin workspace</p>
        <nav className="dl__nav" aria-label="Admin">
          <NavLink to="/admin" end className="dl__link">
            <Icon name="hospital" size={17} />
            <span>Hospitals</span>
          </NavLink>
          <NavLink to="/admin/analytics" className="dl__link">
            <Icon name="grid" size={17} />
            <span>Supply and demand</span>
                      </NavLink>
          <NavLink to="/admin/alerts" className="dl__link">
            <Icon name="info" size={17} />
            <span>Alerts</span>
            {alertCount > 0 && <em className="dl__badge">{alertCount}</em>}
          </NavLink>
          <NavLink to="/admin/support" className="dl__link">
            <Icon name="inbox" size={17} />
            <span>Support inbox</span>
            {unread > 0 && <em className="dl__badge">{unread}</em>}
          </NavLink>
        </nav>

        <button type="button" className="dl__logout" onClick={logout}>
          <Icon name="logout" size={17} /> Logout
        </button>
        <p className="dl__copy">&copy; 2026 Blood Donor Finder</p>
      </aside>

      <div className="dl__main">
        <header className="dl__top">
          <p className="dl__crumbs">
            Admin workspace <span>/</span> <strong>{crumb}</strong>
          </p>
          <UserMenu name="Administrator" sub="Admin" links={[]} onLogout={logout} />
        </header>
        <main className="dl__content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
