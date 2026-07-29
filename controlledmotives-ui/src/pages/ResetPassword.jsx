import { useSearchParams, Link } from "react-router-dom";
import { useState } from "react";
import { api } from "../api";
import "./ForgotPassword.css";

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

        if (!password || !confirm) {
            setError("Please fill in both password fields.");
            return;
        }

        if (password !== confirm) {
            setError("Passwords do not match.");
            return;
        }

        setLoading(true);

        try {
            await api.resetPassword(uid, token, password);
            setDone(true);
        } catch (err) {
            setError(err.message || "Unable to reset password.");
        } finally {
            setLoading(false);
        }
    };

    if (done) {
        return (
            <div className="forgot-password-page">
                <div className="forgot-password-card">

                    <span className="forgot-password-logo">
                        controlled.motives
                    </span>

                    <p className="forgot-password-eyebrow">
                        Password Updated
                    </p>

                    <h1 className="forgot-password-title">
                        You're all set.
                    </h1>

                    <p className="forgot-password-text">
                        Your password has been updated successfully.
                    </p>

                    <Link
                        to="/login"
                        className="forgot-password-button"
                    >
                        Back to Login
                    </Link>

                </div>
            </div>
        );
    }

    return (
        <div className="forgot-password-page">
            <div className="forgot-password-card">

                <span className="forgot-password-logo">
                    controlled.motives
                </span>

                <p className="forgot-password-eyebrow">
                    Secure Password
                </p>

                <h1 className="forgot-password-title">
                    Create New Password
                </h1>

                <p className="forgot-password-text">
                    Choose a strong password you haven't used before.
                </p>

                {error && (
                    <p className="forgot-password-error">
                        {error}
                    </p>
                )}

                <input
                    className="forgot-password-input"
                    type="password"
                    placeholder="New password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                />

                <input
                    className="forgot-password-input"
                    type="password"
                    placeholder="Confirm password"
                    value={confirm}
                    onChange={(e) => setConfirm(e.target.value)}
                    onKeyDown={(e) => {
                        if (e.key === "Enter") submit();
                    }}
                />

                <button
                    className="forgot-password-button"
                    disabled={loading}
                    onClick={submit}
                >
                    {loading ? "Updating..." : "Update Password"}
                </button>

                <p className="forgot-password-footer">
                    <Link to="/login">
                        Back to Login
                    </Link>
                </p>

            </div>
        </div>
    );
}