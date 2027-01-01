
import { useEffect, useState } from 'react';

import './ux.css';
import {
  Link,
  NavLink,
  Route,
  Routes,
  useNavigate,
  useSearchParams,
} from 'react-router-dom';

import { desk, session } from './api';
import { ErrorNote, Field, useAction } from './ui';
import Today from './Today.jsx';
import { WorkEditor, WorkList } from './Works.jsx';
import { NewRoom, RoomDetail, RoomList } from './Rooms.jsx';
import Whisper from './Whisper.jsx';
import { DealList, DealView } from './Deals.jsx';
import Admin from './Admin.jsx';
import Catalogue from './Catalogue.jsx';
import Passports from './Passports.jsx';
import { CollectionView, HoldingView, VaultHome } from './Vault.jsx';


function SignIn({ onSignedIn }) {
  const [searchParams] = useSearchParams();

  // Support both invitation URL formats.
  const invitationCode =
    searchParams.get('code') ||
    searchParams.get('token') ||
    '';

  const [invited, setInvited] = useState(!!invitationCode);

  const [form, setForm] = useState({
    email: '',
    password: '',
    code: invitationCode,
    full_name: '',
    firm: '',
  });

  const { busy, error, run, setError } = useAction();

  // Keep the invitation code synchronized with the URL.
  useEffect(() => {
    if (invitationCode) {
      setInvited(true);

      setForm((previous) => ({
        ...previous,
        code: invitationCode,
      }));
    }
  }, [invitationCode]);

  const set = (key) => (e) => {
    setForm((previous) => ({
      ...previous,
      [key]: e.target.value,
    }));
  };

  const choose = (value) => {
    setInvited(value);
    setError('');
  };

  const submit = (e) => {
    e.preventDefault();

    run(async () => {
      const res = await desk(
        invited ? 'auth/redeem/' : 'auth/login/',
        {
          method: 'POST',
          body: invited
            ? {
                ...form,
                code: form.code.trim(),
                email: form.email.trim(),
                full_name: form.full_name.trim(),
                firm: form.firm.trim(),
              }
            : {
                email: form.email.trim(),
                password: form.password,
              },
        }
      );

      session.set(res.token);
      onSignedIn(res.member);
    });
  };

  return (
    <div className="gate">
      <form className="gate-card" onSubmit={submit}>
        <p className="eyebrow">Private, by invitation</p>

        <h1>The Advisor Desk</h1>

        <div className="seg" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={!invited}
            className={!invited ? 'on' : ''}
            onClick={() => choose(false)}
          >
            Sign in
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={invited}
            className={invited ? 'on' : ''}
            onClick={() => choose(true)}
          >
            Create account
          </button>
        </div>

        <p className="muted gate-help">
          {invited
            ? 'Use the invitation code you were sent, with the same email it was issued to. You choose your own password here. A code works once.'
            : 'Sign in with the email and password you chose when you accepted your invitation.'}
        </p>

        {invited && (
          <>
            <Field
              label="Invitation code"
              hint="Your invitation code has been filled in automatically."
            >
              <input
                required
                value={form.code}
                onChange={set('code')}
                autoComplete="off"
                spellCheck="false"
              />
            </Field>

            <Field label="Full name">
              <input
                required
                value={form.full_name}
                onChange={set('full_name')}
                autoComplete="name"
              />
            </Field>

            <Field label="Firm">
              <input
                required
                value={form.firm}
                onChange={set('firm')}
                autoComplete="organization"
              />
            </Field>
          </>
        )}

        <Field label="Work email">
          <input
            type="email"
            required
            value={form.email}
            onChange={set('email')}
            autoComplete="username"
          />
        </Field>

        <Field
          label={invited ? 'Choose a password' : 'Password'}
          hint={invited ? 'At least 12 characters.' : undefined}
        >
          <input
            type="password"
            required
            minLength={invited ? 12 : undefined}
            value={form.password}
            onChange={set('password')}
            autoComplete={
              invited ? 'new-password' : 'current-password'
            }
          />
        </Field>

        <ErrorNote>{error}</ErrorNote>

        <button className="btn" disabled={busy}>
          {busy
            ? 'One moment…'
            : invited
              ? 'Create my account'
              : 'Sign in'}
        </button>

        {invited && (
          <p className="muted gate-help">
            After you create your account, the operator verifies you
            before the desk opens.
          </p>
        )}
      </form>
    </div>
  );
}


function Account({ member, onSaved }) {
  const [form, setForm] = useState(member);
  const [saved, setSaved] = useState(false);

  const { busy, error, run } = useAction();

  const set = (key) => (e) => {
    setSaved(false);

    setForm((previous) => ({
      ...previous,
      [key]: e.target.value,
    }));
  };

  return (
    <section className="narrow">
      <header className="page-head">
        <div>
          <p className="eyebrow">{member.role_label}</p>
          <h1>Your house style</h1>
        </div>
      </header>

      <p className="lede">
        Clients see this name, colour and contact line on viewing
        rooms and dossiers.
      </p>

      <form
        className="grid"
        onSubmit={(e) => {
          e.preventDefault();

          run(async () => {
            const {
              brand_name,
              brand_accent,
              brand_contact,
            } = form;

            onSaved(
              await desk('me/', {
                method: 'PATCH',
                body: {
                  brand_name,
                  brand_accent,
                  brand_contact,
                },
              })
            );

            setSaved(true);
          });
        }}
      >
        <Field label="Brand name" hint="Defaults to your firm.">
          <input
            value={form.brand_name}
            onChange={set('brand_name')}
          />
        </Field>

        <Field label="Accent colour">
          <input
            type="color"
            value={form.brand_accent}
            onChange={set('brand_accent')}
          />
        </Field>

        <Field label="Contact line" wide>
          <input
            value={form.brand_contact}
            onChange={set('brand_contact')}
            placeholder="Name · telephone · email"
          />
        </Field>

        <div className="wide actions">
          <button className="btn" disabled={busy}>
            Save
          </button>

          {saved && (
            <span className="muted" role="status">
              Saved
            </span>
          )}

          <ErrorNote>{error}</ErrorNote>
        </div>
      </form>
    </section>
  );
}


export default function DeskApp() {
  const [member, setMember] = useState(null);

  const [checking, setChecking] = useState(!!session.get());

  const [loadError, setLoadError] = useState('');

  const navigate = useNavigate();

  const loadMe = () => {
    setLoadError('');
    setChecking(true);

    desk('me/')
      .then(setMember)
      .catch((e) => {
        if (e.status !== 401) {
          setLoadError(e.message);
        }
      })
      .finally(() => setChecking(false));
  };

  useEffect(() => {
    document.title = 'Advisor Desk';

    const out = () => setMember(null);

    window.addEventListener('desk-signed-out', out);

    if (session.get()) {
      loadMe();
    }

    return () => {
      window.removeEventListener('desk-signed-out', out);
    };
  }, []);

  const signOut = async () => {
    try {
      await desk('auth/logout/', {
        method: 'POST',
      });
    } catch {
      // Clear locally regardless.
    }

    session.clear();
    setMember(null);
    navigate('/desk');
  };

  if (checking) {
    return (
      <div className="gate">
        <p className="muted">Opening the desk…</p>
      </div>
    );
  }

  if (loadError) {
    return (
      <div className="gate">
        <div className="gate-card">
          <ErrorNote>{loadError}</ErrorNote>

          <button className="btn" onClick={loadMe}>
            Try again
          </button>
        </div>
      </div>
    );
  }

  if (!member) {
    return <SignIn onSignedIn={setMember} />;
  }

  if (member.status !== 'verified') {
    return (
      <div className="gate">
        <div className="gate-card">
          <p className="eyebrow">Membership received</p>

          <h1>Awaiting verification</h1>

          <p>
            We confirm each member’s identity and professional
            standing by hand before the desk opens.
          </p>

          <button className="btn" onClick={loadMe}>
            Check again
          </button>

          <button className="linkish" onClick={signOut}>
            Sign out
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="desk">
      <header className="top">
        <Link to="/desk" className="wordmark">
          The Advisor Desk
        </Link>

        <nav aria-label="Desk">
          <NavLink to="/desk" end>
            Today
          </NavLink>

          <NavLink to="/desk/works">
            Works
          </NavLink>

          <NavLink to="/desk/browse">
            Browse
          </NavLink>

          <NavLink to="/desk/rooms">
            Viewing rooms
          </NavLink>

          <NavLink to="/desk/vault">
            Vault
          </NavLink>

          <NavLink to="/desk/deals">
            Deals
          </NavLink>

          <NavLink to="/desk/passports">
            Passports
          </NavLink>

          <NavLink to="/desk/whisper">
            Whisper
          </NavLink>

          {member.is_operator && (
            <NavLink to="/desk/members">
              Members
            </NavLink>
          )}

          <NavLink to="/desk/account">
            {member.brand_name || member.firm}
          </NavLink>

          <button className="linkish" onClick={signOut}>
            Sign out
          </button>
        </nav>
      </header>

      <main className="page">
        <Routes>
          <Route
            index
            element={<Today member={member} />}
          />

          <Route
            path="works"
            element={<WorkList />}
          />

          <Route
            path="works/:id"
            element={<WorkEditor />}
          />

          <Route
            path="rooms"
            element={<RoomList />}
          />

          <Route
            path="rooms/new"
            element={<NewRoom member={member} />}
          />

          <Route
            path="rooms/:id"
            element={<RoomDetail />}
          />

          <Route
            path="vault"
            element={<VaultHome />}
          />

          <Route
            path="vault/holdings/:id"
            element={<HoldingView />}
          />

          <Route
            path="vault/:id"
            element={<CollectionView />}
          />

          <Route
            path="deals"
            element={<DealList />}
          />

          <Route
            path="deals/:id"
            element={<DealView />}
          />

          <Route
            path="passports"
            element={<Passports />}
          />

          <Route
            path="whisper"
            element={<Whisper />}
          />

          <Route
            path="browse"
            element={<Catalogue />}
          />

          {member.is_operator && (
            <Route
              path="members"
              element={<Admin />}
            />
          )}

          <Route
            path="account"
            element={
              <Account
                member={member}
                onSaved={setMember}
              />
            }
          />

          <Route
            path="*"
            element={
              <p>
                That page does not exist.{' '}
                <Link to="/desk">Return to Today</Link>
              </p>
            }
          />
        </Routes>
      </main>
    </div>
  );
}
