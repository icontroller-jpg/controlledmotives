// hooks/useGoogleOneTap.js
import { useEffect, useRef } from "react";
import { api } from "../api";
import { decodeJwt, postGoogleToken } from "../lib/googleAuth";

export function useGoogleOneTap({ onPending, onWaking, onSuccess, onError, onNotDisplayed }) {
  // Always call the latest callbacks without re-running the effect.
  const cb = useRef({});
  cb.current = { onPending, onWaking, onSuccess, onError, onNotDisplayed };

  useEffect(() => {
    const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;
    if (!clientId) {
      cb.current.onError?.("VITE_GOOGLE_CLIENT_ID is not set");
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
          cb.current.onNotDisplayed?.(); // tell Login the popup won't work on this device
        }
      });
    }

    async function handleCredential({ credential }) {
      // 1. Show the user as signed in IMMEDIATELY, from the claims inside
      //    Google's token. Display only: nothing is trusted until the
      //    backend verifies the token below.
      const claims = decodeJwt(credential);
      cb.current.onPending?.({
        name: claims?.name || "",
        givenName: claims?.given_name || "",
        email: claims?.email || "",
        picture: claims?.picture || "",
      });

      try {
        // 2. Send it to the backend, retrying while Render wakes up.
        const res = await postGoogleToken(credential, {
          exp: claims?.exp,
          onWaking: () => cb.current.onWaking?.(),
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

          // Fills in username / is_staff. The backend is awake by now (the
          // call above just succeeded), so this one is fast.
          await api.syncUserFromMe(data.access);
        }

        cb.current.onSuccess?.(data);

      } catch (err) {
        console.error("Google auth failed:", err);
        cb.current.onError?.(err.message);
      }
    }

  }, []);
}