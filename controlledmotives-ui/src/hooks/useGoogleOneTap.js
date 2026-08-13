// hooks/useGoogleOneTap.js
import { useEffect } from "react";
import { api } from "../api";

const BASE = import.meta.env.VITE_API_URL || "https://controlledmotives-jpg.onrender.com";

export function useGoogleOneTap({ onSuccess, onError, onNotDisplayed }) {
  useEffect(() => {
    const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;
    if (!clientId) {
      onError?.("VITE_GOOGLE_CLIENT_ID is not set");
      return;
    }

    if (!document.getElementById("google-gsi")) {
      const script = document.createElement("script");
      script.id = "google-gsi";
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.onload = init;
      document.body.appendChild(script);
    } else if (window.google) {
      init();
    }

    function init() {
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: handleCredential,
        auto_select: false,
        cancel_on_tap_outside: true,
        use_fedcm_for_prompt: false,
        itp_support: true,
      });

      window.google.accounts.id.prompt((notification) => {
        console.log("prompt notification:", notification.getMomentType());
        if (notification.isNotDisplayed() || notification.isSkippedMoment()) {
          console.log(
            "reason:",
            notification.getNotDisplayedReason?.() ||
            notification.getSkippedReason?.()
          );
          onNotDisplayed?.(); // tell Login the popup won't work on this device
        }
      });
    }

    async function handleCredential({ credential }) {
      try {
        const res = await fetch(`${BASE}/api/google_auth/`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token: credential }),
        });

        const text = await res.text();

        let data;
        try {
          data = text ? JSON.parse(text) : {};
        } catch {
          console.error("Invalid JSON from backend:", text);
          throw new Error("Server returned invalid JSON");
        }

        console.log("Google auth response:", data);

        if (!res.ok) {
          throw new Error(data?.error || `Auth failed (${res.status})`);
        }

        if (data.access) {
          localStorage.setItem("access_token", data.access);
          localStorage.setItem("refresh_token", data.refresh);

          // google_auth returns user_type at the top level (not nested
          // under `user` like /api/me/ does) — store it directly so it's
          // available immediately, same as the password-login path.
          if (data.user_type) {
            localStorage.setItem("user_type", data.user_type);
          }

          // CHANGED — this hook previously stopped here, so a One Tap
          // login never wrote user_type/username/is_staff to localStorage
          // at all (unlike login()/handleOAuthCallback in api.js). That's
          // what caused is_staff to stay null after signing in this way.
          // syncUserFromMe hits /api/me/ with the fresh token and fills
          // in the rest, is_staff included.
          await api.syncUserFromMe(data.access);
        }

        onSuccess?.(data);

      } catch (err) {
        console.error("Google auth failed:", err);
        onError?.(err.message);
      }
    }

  }, []);
}