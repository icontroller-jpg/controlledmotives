import { useEffect } from "react";
import { useNavigate } from "react-router-dom";

export default function AuthCallback() {
  const navigate = useNavigate();

  useEffect(() => {
    const params  = new URLSearchParams(window.location.search);
    const access   = params.get("access");
    const refresh  = params.get("refresh");
    const userType = params.get("user_type");
    const isNew    = params.get("is_new") === "true";

    if (access) {
      localStorage.setItem("access_token",  access);
      localStorage.setItem("refresh_token", refresh);
      if (userType) localStorage.setItem("user_type", userType);

      // New Google users go to complete-profile to pick a username
      // Returning users go straight home
      navigate(isNew ? "/complete-profile" : "/", { replace: true });
    } else {
      navigate("/login", { replace: true });
    }
  }, []);

  return <p style={{ padding: 40, textAlign: 'center' }}>Signing you in…</p>;
}