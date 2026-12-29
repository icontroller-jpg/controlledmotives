import { Link } from 'react-router-dom';

import { desk } from './api';
import { ErrorNote, useLoad, when } from './ui';

const LABEL = {
  enquiry: 'Reply', intro: 'Decide', forward: 'Check', interest: 'Follow up',
  match: 'Review', expiring: 'Closing', unopened: 'Nudge', check: 'Decide', valuation: 'Refresh', deal: 'Deal', passport: 'KYC', shipment: 'Shipment',
};


const AREAS = [
  ['/desk/works', 'Works', 'Your inventory. Record each work once, with its images and provenance.'],
  ['/desk/rooms', 'Viewing rooms', 'Send a private, expiring link to a client. See what they looked at.'],
  ['/desk/vault', 'Vault', 'A family’s collection: where each work is, its insurance value, cost and history.'],
  ['/desk/deals', 'Deals', 'Agree a sale with other advisers. Commissions stay private. A licensed partner holds the money.'],
  ['/desk/passports', 'Passports', 'A reusable record that a client was verified, and when. Share it for a limited time.'],
  ['/desk/whisper', 'Whisper', 'Say what you want to buy or sell, anonymously. Identity is shared only when you both accept.'],
];

function Guide() {
  return (
    <div>
      <h2>Where things are</h2>
      <ul className="guide">
        {AREAS.map(([to, name, text]) => (
          <li key={to}><Link to={to}><strong>{name}</strong><span>{text}</span></Link></li>
        ))}
      </ul>
    </div>
  );
}

export default function Today({ member }) {
  const { data, error, loading } = useLoad(() => desk('today/'), []);
  if (loading) return <p className="muted">Gathering today’s activity…</p>;
  if (!data) return <ErrorNote>{error}</ErrorNote>;
  const { attention, counts } = data;
  const target = (a) => a.link || (a.room ? `/desk/rooms/${a.room}` : '/desk/whisper');

  return (
    <section>
      <header className="page-head">
        <div>
          <p className="eyebrow">{new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}</p>
          <h1>Good to see you, {member.full_name.split(' ')[0]}.</h1>
        </div>
        <div className="actions">
          <Link className="btn quiet" to="/desk/works/new">Add a work</Link>
          <Link className="btn" to="/desk/rooms/new">New viewing room</Link>
        </div>
      </header>

      <dl className="figures">
        <div><dt>Works in inventory</dt><dd>{counts.works}</dd></div>
        <div><dt>Rooms open</dt><dd>{counts.live_rooms}</dd></div>
        <div><dt>Client viewing minutes, all time</dt><dd>{counts.viewing_minutes}</dd></div>
      </dl>

      <h2>Needs your attention</h2>
      {attention.length === 0 && (
        <div className="empty">
          <p>{counts.works === 0
            ? 'Start by recording one work. A tear sheet and a private room follow from it.'
            : 'All quiet. Client activity and introductions will appear here.'}</p>
          {counts.works === 0 && <Link className="btn" to="/desk/works/new">Record your first work</Link>}
        </div>
      )}
      <ul className="rows">
        {attention.map((a, i) => (
          <li key={i}>
            <Link to={target(a)}>
              <span className={`tag tag-${a.kind}`}>{LABEL[a.kind]}</span>
              <span className="grow"><strong>{a.title}</strong><small>{a.detail}</small></span>
              <time>{a.kind === 'expiring' ? `Closes ${when(a.at)}` : a.at ? when(a.at) : ''}</time>
            </Link>
          </li>
        ))}
      </ul>
      <Guide />
    </section>
  );
}