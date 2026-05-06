import { Link } from 'react-router-dom';
import './ArtistCard.css';

export default function ArtistCard({ artist, index = 0 }) {
  const { id, user, bio, profile_picture, category, is_trending, medium } = artist;
  const name = user?.username || 'Unknown Artist';

  return (

    <Link
      to={`/profile/${user?.username}`}
      className="artist-card"
      style={{ animationDelay: `${index * 0.07}s` }}
    >
      <div className="artist-card__avatar-wrap">
        {profile_picture ? (
          <img src={profile_picture} alt={name} className="artist-card__avatar" loading="lazy" />
        ) : (
          <div className="artist-card__avatar-placeholder">
            {name.charAt(0).toUpperCase()}
          </div>
        )}
        {is_trending && <span className="artist-card__badge">Trending</span>}
      </div>

      <div className="artist-card__info">
        <h3 className="artist-card__name">{name}</h3>
        {category && <p className="artist-card__category">{category}</p>}
      </div>
    </Link>
  );
}