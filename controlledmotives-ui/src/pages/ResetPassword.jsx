import { useSearchParams } from "react-router-dom";
import { useState } from "react";
import { api } from "../api";

export default function ResetPassword() {

    const [params] = useSearchParams();

    const uid = params.get("uid");
    const token = params.get("token");

    const [password, setPassword] = useState("");
    const [confirm, setConfirm] = useState("");

    const [done, setDone] = useState(false);

    const submit = async () => {

        if (password !== confirm) {
            alert("Passwords don't match.");
            return;
        }

        await api.resetPassword(uid, token, password);

        setDone(true);
    };

    if (done) {
        return (
            <div className="auth-page">
                <h1>Password Updated</h1>

                <p>
                    You can now sign in with your new password.
                </p>
            </div>
        );
    }

    return (
        <div className="auth-page">

            <h1>Create New Password</h1>

            <input
                type="password"
                placeholder="New password"
                value={password}
                onChange={e=>setPassword(e.target.value)}
            />

            <input
                type="password"
                placeholder="Confirm password"
                value={confirm}
                onChange={e=>setConfirm(e.target.value)}
            />

            <button onClick={submit}>
                Update Password
            </button>

        </div>
    );
}