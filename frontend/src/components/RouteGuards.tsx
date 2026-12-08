import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { hasPermission, type UiPermission } from "../permissions";

export const RequireAuth = ({ children }: { children: JSX.Element }) => {
  const { session } = useAuth();
  const location = useLocation();
  if (!session) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return children;
};

export const RequirePermission = ({ permission, children }: { permission: UiPermission; children: JSX.Element }) => {
  const { session } = useAuth();
  if (!session || !hasPermission(session, permission)) {
    return <Navigate to="/app/chat" replace />;
  }
  return children;
};
