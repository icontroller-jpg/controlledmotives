// hooks/useGoogleOneTap.js
import { useEffect } from "react";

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
        }

        onSuccess?.(data);

      } catch (err) {
        console.error("Google auth failed:", err);
        onError?.(err.message);
      }
    }

  }, []);
}