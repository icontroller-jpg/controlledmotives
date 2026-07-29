import { useSearchParams, Link } from "react-router-dom";
import { useState } from "react";
import { api } from "../api";
import "./ResetPassword.css";

export default function ResetPassword() {
    const [params] = useSearchParams();

    const uid = params.get("uid");
    const token = params.get("token");

    const [password, setPassword] = useState("");
    const [confirm, setConfirm] = useState("");

    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [done, setDone] = useState(false);

    const submit = async () => {
        setError("");

        if (!uid || !token) {
            setError("This password reset link is invalid or has expired.");
            return;
        }

        if (!password || !confirm) {
            setError("Please complete both password fields.");
            return;
        }

        if (password !== confirm) {
            setError("Passwords do not match.");
            return;
        }

        if (password.length < 8) {
            setError("Password must be at least 8 characters.");
            return;
        }

        setLoading(true);

        try {
            await api.resetPassword(uid, token, password);
            setDone(true);
        } catch (err) {
            setError(err.message || "Unable to update your password.");
        } finally {
            setLoading(false);
        }
    };

    if (done) {
        return (
            <div className="reset-password-page">
                <div className="reset-password-card">

                    <span className="reset-password-logo">
                        controlled.motives
                    </span>

                    <p className="reset-password-eyebrow">
                        Password Updated
                    </p>

                    <h1 className="reset-password-title">
                        You're all set.
                    </h1>

                    <p className="reset-password-text">
                        Your password has been updated successfully.
                        You can now sign in using your new password.
                    </p>

                    <Link
                        to="/login"
                        className="reset-password-button reset-password-button-link"
                    >
                        Back to Login
                    </Link>

                </div>
            </div>
        );
    }

    return (
        <div className="reset-password-page">

            <div className="reset-password-card">

                <span className="reset-password-logo">
                    controlled.motives
                </span>

                <p className="reset-password-eyebrow">
                    Secure Password
                </p>

                <h1 className="reset-password-title">
                    Create New Password
                </h1>

                <p className="reset-password-text">
                    Choose a strong password to protect your account.
                </p>

                {error && (
                    <p className="reset-password-error">
                        {error}
                    </p>
                )}

                <div className="reset-password-field">

                    <label className="reset-password-label">
                        New Password
                    </label>

                    <input
                        className="reset-password-input"
                        type="password"
                        placeholder="••••••••"
                        autoComplete="new-password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                    />

                </div>

                <div className="reset-password-field">

                    <label className="reset-password-label">
                        Confirm Password
                    </label>

                    <input
                        className="reset-password-input"
                        type="password"
                        placeholder="••••••••"
                        autoComplete="new-password"
                        value={confirm}
                        onChange={(e) => setConfirm(e.target.value)}
                        onKeyDown={(e) => {
                            if (e.key === "Enter") {
                                submit();
                            }
                        }}
                    />

                </div>

                <button
                    type="button"
                    className="reset-password-button"
                    disabled={loading}
                    onClick={submit}
                >
                    {loading ? "Updating..." : "Update Password"}
                </button>

                <p className="reset-password-footer">
                    Remember your password?{" "}
                    <Link to="/login">
                        Sign In
                    </Link>
                </p>

            </div>

        </div>
    );
}