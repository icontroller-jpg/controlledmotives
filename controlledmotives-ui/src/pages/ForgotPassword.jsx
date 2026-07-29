import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import "./ForgotPassword.css";

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const submit = async () => {
    if (!email) {
      setError("Please enter your email address.");
      return;
    }

    setError("");
    setLoading(true);

    try {
      await api.forgotPassword(email);
      setSent(true);
    } catch (err) {
      setError(err.message || "Unable to send reset email.");
    } finally {
      setLoading(false);
    }
  };

  if (sent) {
    return (
      <div className="forgot">
        <div className="forgot__card">
          <p className="forgot__eyebrow">Password recovery</p>

          <h1 className="forgot__title">
            Check your
            <span> inbox.</span>
          </h1>

          <p className="forgot__text">
            If an account exists with that email address, we've sent a secure
            password reset link.
          </p>

          <Link to="/login" className="forgot__button forgot__button--secondary">
            Back to sign in
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="forgot">
      <div className="forgot__card">
        <p className="forgot__eyebrow">Password recovery</p>

        <h1 className="forgot__title">
          Forgotten your
          <span> password?</span>
        </h1>

        <p className="forgot__text">
          Enter the email linked to your account and we'll send you a secure
          reset link.
        </p>

        {error && <p className="forgot__error">{error}</p>}

        <div className="forgot__field">
          <label>Email</label>

          <input
            type="email"
            placeholder="your@email.com"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>

        <button
          className="forgot__button"
          disabled={loading}
          onClick={submit}
        >
          {loading ? "Sending..." : "Send reset link"}
        </button>

        <p className="forgot__footer">
          Remembered your password?
          <Link to="/login"> Sign in</Link>
        </p>
      </div>
    </div>
  );
}