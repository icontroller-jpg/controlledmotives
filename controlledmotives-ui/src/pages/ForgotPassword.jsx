import { useState } from "react";
import { api } from "../api";

export default function ForgotPassword() {
    const [email, setEmail] = useState("");
    const [sent, setSent] = useState(false);
    const [loading, setLoading] = useState(false);

    const submit = async () => {
        if (!email) return;

        setLoading(true);

        try {
            await api.forgotPassword(email);
            setSent(true);
        } finally {
            setLoading(false);
        }
    };

    if (sent) {
        return (
            <div className="auth-page">
                <h1>Check your email</h1>

                <p>
                    If an account exists, we've sent you a password reset link.
                </p>
            </div>
        );
    }

    return (
        <div className="auth-page">

            <h1>Forgot Password</h1>

            <p>
                Enter your email and we'll send you a secure reset link.
            </p>

            <input
                type="email"
                value={email}
                onChange={e=>setEmail(e.target.value)}
                placeholder="Email"
            />

            <button
                onClick={submit}
                disabled={loading}
            >
                {loading ? "Sending..." : "Send reset link"}
            </button>

        </div>
    );
}