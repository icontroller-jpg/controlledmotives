import { useEffect } from "react";
import { useNavigate } from "react-router-dom";

export default function AuthCallback() {
  const navigate = useNavigate();

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);

    const access = params.get("access");
    const refresh = params.get("refresh");

    if (access) {
      localStorage.setItem("access_token", access);
      localStorage.setItem("refresh_token", refresh);

      // clean URL + redirect
      navigate("/", { replace: true });
    } else {
      navigate("/login", { replace: true });
    }
  }, []);

  return <p>Signing you in...</p>;
}