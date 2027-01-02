
import { useState } from 'react';

import { desk, socialAdminDesk } from '../desk/api';
import { CopyButton, ErrorNote, Field, day, useAction, useLoad } from './ui';

const STATUS = {
  pending: 'Waiting for you to verify',
  verified: 'Verified',
  suspended: 'Suspended',
};

// The frontend flag controls presentation only.
// Backend permissions remain authoritative.
const isSocialAdmin = () =>
  localStorage.getItem('is_staff') === 'true';

function adminRequest(path, options = {}) {
  return isSocialAdmin()
    ? socialAdminDesk(path, options)
    : desk(path, options);
}

function InviteForm({ roles, onDone }) {
  const [form, setForm] = useState({
    email: '',
    role: roles[0]?.value || 'art_advisor',
    days: 7,
  });

  const [made, setMade] = useState(null);
  const { busy, error, run } = useAction();

  const set = (k) => (e) =>
    setForm({ ...form, [k]: e.target.value });

  const submit = (e) => {
    e.preventDefault();

    return run(async () => {
      // Invitation creation remains Desk-operator-only.
      const res = await desk('admin/invitations/', {
        method: 'POST',
        body: {
          ...form,
          days: Number(form.days),
        },
      });

      setMade(res);
      setForm({ ...form, email: '' });
      onDone();
    });
  };

  const message = made &&
    `Your invitation code for the private desk: ${made.code}
Use it with this email address: ${made.email}
It works once and expires on ${day(made.expires_at)}.`;

  return (
    <div>
      <form className="panel grid" onSubmit={submit}>
        <h3 className="wide">Invite someone</h3>

        <Field
          label="Their work email"
          hint="The code only works with exactly this address."
        >
          <input
            type="email"
            required
            value={form.email}
            onChange={set('email')}
            autoComplete="off"
          />
        </Field>

        <Field label="Their role">
          <select value={form.role} onChange={set('role')}>
            {roles.map((r) => (
              <option key={r.value} value={r.value}>
                {r.label}
              </option>
            ))}
          </select>
        </Field>

        <Field label="Valid for (days)">
          <input
            type="number"
            min="1"
            max="30"
            required
            value={form.days}
            onChange={set('days')}
          />
        </Field>

        <div className="wide actions">
          <button className="btn" disabled={busy}>
            Create invitation code
          </button>
          <ErrorNote>{error}</ErrorNote>
        </div>
      </form>

      {made && (
        <div className="panel code-made" role="status">
          <p className="eyebrow">
            Shown once. It cannot be recovered after you leave this page.
          </p>

          <p className="code-big">{made.code}</p>

          <p className="muted">
            For {made.email} · {made.role} · valid until{' '}
            {day(made.expires_at)}. Send it by a different route from
            the email itself, such as a call or a message.
          </p>

          <div className="actions">
            <CopyButton text={made.code}>Copy code</CopyButton>
            <CopyButton text={message}>
              Copy a ready-to-send message
            </CopyButton>

            <button
              type="button"
              className="linkish"
              onClick={() => setMade(null)}
            >
              Hide
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function PlatformCollection() {
  const { data, error, reload } = useLoad(
    () => desk('admin/catalogue/'),
    []
  );

  const { busy, error: actionError, run } = useAction();

  const toggle = (a) =>
    run(async () => {
      await desk(`admin/catalogue/${a.id}/`, {
        method: 'POST',
        body: { listed: !a.listed },
      });

      await reload();
    });

  const listed = (data || []).filter((a) => a.listed).length;

  return (
    <div>
      <h2>
        Platform collection{' '}
        {data && (
          <span className="badge">
            {listed} shown to advisors
          </span>
        )}
      </h2>

      <p className="muted">
        Every artwork that artists have put up for sale (the same ones
        as the public feed) is shown to advisors, who can add them to
        their own works. Hide any you do not want shared this way,
        for example if the artist has not agreed.
      </p>

      <ErrorNote>{error || actionError}</ErrorNote>

      <table>
        <tbody>
          {(data || []).map((a) => (
            <tr key={a.id}>
              <th scope="row">
                {a.title}
                <small>
                  {a.artist_name} · {a.art_type}
                </small>
              </th>

              <td>
                {a.currency} {Number(a.price).toLocaleString()}
              </td>

              <td className="right">
                <button
                  className={a.listed ? 'linkish danger' : 'btn'}
                  disabled={busy}
                  onClick={() => toggle(a)}
                >
                  {a.listed
                    ? 'Hide from advisors'
                    : 'Show to advisors'}
                </button>
              </td>
            </tr>
          ))}

          {data && data.length === 0 && (
            <tr>
              <td className="muted">
                No artworks are currently for sale.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

export default function Admin() {
  const socialAdmin = isSocialAdmin();

  const { data, error, reload } = useLoad(
    () => adminRequest('admin/overview/'),
    []
  );

  const { busy, error: actionError, run } = useAction();

  if (!data) {
    return error
      ? <ErrorNote>{error}</ErrorNote>
      : <p className="muted">Opening…</p>;
  }

  const setStatus = (m, status) => {
    const text =
      status === 'verified'
        ? `Verify ${m.full_name} (${m.email})? Only do this once you have checked who they are. They will get full access to the desk.`
        : `Suspend ${m.full_name}? They are signed out everywhere straight away.`;

    if (window.confirm(text)) {
      run(async () => {
        await adminRequest(`admin/members/${m.id}/status/`, {
          method: 'POST',
          body: { status },
        });

        await reload();
      });
    }
  };

  const revoke = (i) =>
    window.confirm(`Cancel the invitation for ${i.email}?`) &&
    run(async () => {
      await desk(`admin/invitations/${i.id}/revoke/`, {
        method: 'POST',
        body: {},
      });

      await reload();
    });

  const members = data.members || [];
  const invitations = data.invitations || [];
  const roles = data.roles || [];

  const waiting = members.filter(
    (m) => m.status === 'pending'
  ).length;

  return (
    <section>
      <header className="page-head">
        <div>
          <p className="eyebrow">
            {socialAdmin ? 'Platform administration' : 'Operator'}
          </p>

          <h1>Members</h1>
        </div>
      </header>

      <p className="lede">
        {socialAdmin
          ? 'Review Advisor Desk membership applications. Verify members only after checking their identity, or suspend access when necessary.'
          : 'Invite people, then verify them before they can use the desk. Verify only after you have checked who they are, for example by calling them on a number you found yourself.'}
      </p>

      <ErrorNote>{actionError}</ErrorNote>

      {/* Invitations are exclusively for Desk operators. */}
      {!socialAdmin && (
        <>
          {roles.length > 0 && (
            <InviteForm roles={roles} onDone={reload} />
          )}
        </>
      )}

      <h2>
        People{' '}
        {waiting > 0 && (
          <span className="badge">{waiting} waiting</span>
        )}
      </h2>

      <table>
        <thead>
          <tr>
            <th>Name</th>
            <th>Firm and role</th>
            <th>Status</th>
            <th />
          </tr>
        </thead>

        <tbody>
          {members.map((m) => (
            <tr
              key={m.id}
              className={m.status === 'pending' ? 'needs' : ''}
            >
              <th scope="row">
                {m.full_name}
                <small>
                  {m.email}
                  {m.is_operator ? ' · operator' : ''}
                </small>
              </th>

              <td>
                {m.firm}
                <small>{m.role}</small>
              </td>

              <td>
                {STATUS[m.status]}
                <small>
                  {m.status === 'verified'
                    ? `since ${day(m.verified_at)}`
                    : `joined ${day(m.joined)}`}
                </small>
              </td>

              <td className="right">
                {m.status !== 'verified' && (
                  <button
                    className="btn"
                    disabled={busy}
                    onClick={() => setStatus(m, 'verified')}
                  >
                    Verify
                  </button>
                )}

                {m.status === 'verified' && !m.is_operator && (
                  <button
                    className="linkish danger"
                    disabled={busy}
                    onClick={() => setStatus(m, 'suspended')}
                  >
                    Suspend
                  </button>
                )}
              </td>
            </tr>
          ))}

          {members.length === 0 && (
            <tr>
              <td colSpan="4" className="muted">
                No members found.
              </td>
            </tr>
          )}
        </tbody>
      </table>

      {/* Platform catalogue remains Desk-authenticated. */}
      <PlatformCollection />

      {/* Invitation management remains Desk-operator-only. */}
      {!socialAdmin && (
        <>
          <h2>Invitations</h2>

          <table>
            <tbody>
              {invitations.map((i) => (
                <tr key={i.id}>
                  <th scope="row">
                    {i.email}
                    <small>{i.role}</small>
                  </th>

                  <td>
                    {{
                      open: `Open until ${day(i.expires_at)}`,
                      used: 'Used',
                      expired: 'Expired or cancelled',
                    }[i.state]}

                    <small>created {day(i.created)}</small>
                  </td>

                  <td className="right">
                    {i.state === 'open' && (
                      <button
                        className="linkish danger"
                        disabled={busy}
                        onClick={() => revoke(i)}
                      >
                        Cancel
                      </button>
                    )}
                  </td>
                </tr>
              ))}

              {invitations.length === 0 && (
                <tr>
                  <td className="muted">
                    No invitations yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}
