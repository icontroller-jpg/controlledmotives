
import { useEffect, useRef } from "react";
import { api } from "../api";
import {
  decodeJwt,
  postGoogleToken,
} from "../lib/googleAuth";

export function useGoogleOneTap({
  onPending,
  onWaking,
  onSuccess,
  onError,
  onNotDisplayed,
}) {
  const cb = useRef({});

  cb.current = {
    onPending,
    onWaking,
    onSuccess,
    onError,
    onNotDisplayed,
  };

  useEffect(() => {
    let cancelled = false;

    const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;

    if (!clientId) {
      cb.current.onError?.(
        "VITE_GOOGLE_CLIENT_ID is not set"
      );
      return;
    }

    function handleCredential({ credential }) {
      authenticate(credential);
    }

    async function authenticate(credential) {
      try {
        if (!credential) {
          throw new Error(
            "Google did not return an ID token."
          );
        }

        const claims = decodeJwt(credential);

        cb.current.onPending?.({
          name: claims?.name || "",
          givenName: claims?.given_name || "",
          email: claims?.email || "",
          picture: claims?.picture || "",
        });

        // The backend verifies the Google token.
        // This function returns parsed JSON, not a Fetch Response.
        const data = await postGoogleToken(credential);

        if (cancelled) return;

        console.log("Google auth response:", data);

        if (!data?.access) {
          throw new Error(
            data?.detail ||
            data?.error ||
            "Authentication succeeded without an access token."
          );
        }

        localStorage.setItem(
          "access_token",
          data.access
        );

        if (data.refresh) {
          localStorage.setItem(
            "refresh_token",
            data.refresh
          );
        }

        if (data.user_type) {
          localStorage.setItem(
            "user_type",
            data.user_type
          );
        }

        // Synchronize the authenticated user profile.
        await api.syncUserFromMe(data.access);

        if (cancelled) return;

        cb.current.onSuccess?.(data);

      } catch (error) {
        if (cancelled) return;

        console.error("Google auth failed:", error);

        cb.current.onError?.(
          error?.message ||
          "Google authentication failed."
        );
      }
    }

    function init() {
      if (cancelled) return;

      if (!window.google?.accounts?.id) {
        cb.current.onError?.(
          "Google Identity Services failed to load."
        );
        return;
      }

      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: handleCredential,
        auto_select: false,
        cancel_on_tap_outside: true,
        use_fedcm_for_prompt: false,
        itp_support: true,
      });

      window.google.accounts.id.prompt(notification => {
        console.log(
          "prompt notification:",
          notification.getMomentType()
        );

        if (
          notification.isNotDisplayed() ||
          notification.isSkippedMoment()
        ) {
          console.log(
            "reason:",
            notification.getNotDisplayedReason?.() ||
            notification.getSkippedReason?.()
          );

          cb.current.onNotDisplayed?.();
        }
      });
    }

    const existingScript = document.getElementById("google-gsi");

    if (window.google?.accounts?.id) {
      init();
    } else if (existingScript) {
      existingScript.addEventListener("load", init, {
        once: true,
      });
    } else {
      const script = document.createElement("script");

      script.id = "google-gsi";
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.onload = init;

      script.onerror = () => {
        cb.current.onError?.(
          "Unable to load Google Identity Services."
        );
      };

      document.body.appendChild(script);
    }

    return () => {
      cancelled = true;
    };
  }, []);
}
