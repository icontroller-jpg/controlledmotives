import { useState, useEffect, useCallback, useRef } from 'react';
import { api } from '../api';
import StoryViewer from './StoriesViewer';
import StoryUpload from './StoriesUpload';
import './StoriesBar.css';

const MAX_RETRIES = 4;
const RETRY_DELAY_MS = 3000;

function StoriesBarSkeleton() {
  return (
    <div className="stories-bar">
      <div className="stories-scroll">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="story-skeleton">
            <div className="story-skeleton__ring" />
            <div className="story-skeleton__label" />
          </div>
        ))}
      </div>
    </div>
  );
}

export default function StoriesBar() {
  const [feed,        setFeed]        = useState([]);
  const [meId,        setMeId]        = useState(null);
  const [loading,     setLoading]     = useState(true);
  const [viewingUser, setViewingUser] = useState(null);
  const [uploading,   setUploading]   = useState(false);
  const retryCount = useRef(0);
  const retryTimer = useRef(null);

  const loadFeed = useCallback(() => {
    api.getStoryFeed()
      .then(data => {
        retryCount.current = 0;
        setMeId(data.me != null ? Number(data.me) : null);
        setFeed(Array.isArray(data.feed) ? data.feed : []);
        setLoading(false);
      })
      .catch(err => {
        console.warn('StoriesBar fetch failed:', err.message);
        const isSessionErr = err.message.includes('Session expired');
        if (isSessionErr) { setLoading(false); return; }
        if (retryCount.current < MAX_RETRIES) {
          retryCount.current += 1;
          retryTimer.current = setTimeout(loadFeed, RETRY_DELAY_MS);
        } else {
          setLoading(false);
        }
      });
  }, []);

  useEffect(() => {
    loadFeed();
    return () => { if (retryTimer.current) clearTimeout(retryTimer.current); };
  }, [loadFeed]);

  const myEntry      = feed.find(e => Number(e.user_id) === meId);
  const otherEntries = feed.filter(e => Number(e.user_id) !== meId);

  // ─── Open a story group — pass isOwn so viewer knows whose stories these are ───
  const handleStoryClick = (entry) => {
    setViewingUser({
      stories:  entry.stories,
      username: entry.username,
      isOwn:    Number(entry.user_id) === meId, // ← tells viewer if it's your story
    });
    const firstUnseen = entry.stories.find(s => !s.viewed_by_me);
    if (firstUnseen) api.markStoryViewed(firstUnseen.id).catch(() => {});
  };

  const handleUploadComplete = useCallback((newStory) => {
    setUploading(false);
    setFeed(prev => {
      const existing = prev.find(e => Number(e.user_id) === meId);
      if (existing) {
        return prev.map(e =>
          Number(e.user_id) === meId
            ? { ...e, stories: [newStory, ...(e.stories || [])], has_unseen: true }
            : e
        );
      }
      return [{
        user_id:     meId,
        username:    newStory.username,
        story_count: 1,
        has_unseen:  true,
        stories:     [newStory],
      }, ...prev];
    });
  }, [meId]);

  // ─── Called by StoryViewer after marking a story viewed ──────────────────
  // Increments views_count optimistically and flips viewed_by_me
  const handleViewed = useCallback((id) => {
    setFeed(prev => prev.map(entry => {
      const hasStory = entry.stories.some(s => s.id === id);
      if (!hasStory) return entry;

      const updatedStories = entry.stories.map(s =>
        s.id === id
          ? { ...s, viewed_by_me: true, views_count: (s.views_count || 0) + 1 }
          : s
      );
      return {
        ...entry,
        stories:    updatedStories,
        has_unseen: updatedStories.some(s => !s.viewed_by_me),
      };
    }));
  }, []);

  // ─── Called by StoryViewer when a story is deleted ───────────────────────
  const handleDelete = useCallback((storyId) => {
    setFeed(prev =>
      prev
        .map(entry => ({
          ...entry,
          stories: entry.stories.filter(s => s.id !== storyId),
        }))
        .filter(entry => entry.stories.length > 0)
    );
  }, []);

  if (loading) return <StoriesBarSkeleton />;

  const myRingClass = myEntry
    ? (myEntry.has_unseen ? 'story-ring story-ring--active' : 'story-ring story-ring--viewed')
    : 'story-ring story-ring--add';

  return (
    <>
      <div className="stories-bar">
        <div className="stories-scroll">

          {myEntry && (
            <button
              className="story story--add-more"
              onClick={() => setUploading(true)}
              aria-label="Add another story"
            >
              <div className="story-ring story-ring--add">
                <div className="story-avatar story-avatar--add" style={{ padding: 0, overflow: 'hidden' }}>
                  <span className="story-add-icon">+</span>
                </div>
              </div>
              <span className="story-name">+ story</span>
            </button>
          )}

          <button
            className="story story--add"
            onClick={() => myEntry ? handleStoryClick(myEntry) : setUploading(true)}
            aria-label="Your story"
          >
            <div className={myRingClass}>
              <div className="story-avatar story-avatar--add" style={{ padding: 0, overflow: 'hidden' }}>
                {myEntry?.avatar
                  ? <img
                      src={myEntry.avatar}
                      alt="your story"
                      style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: '50%' }}
                    />
                  : <span className="story-add-icon">
                      {myEntry ? (myEntry.username || '??').slice(0, 2).toUpperCase() : '+'}
                    </span>
                }
              </div>
            </div>
            <span className="story-name">your story</span>
          </button>

          {otherEntries.map(entry => (
            <StoryEntry
              key={entry.user_id}
              entry={entry}
              onClick={() => handleStoryClick(entry)}
            />
          ))}

        </div>
      </div>

      {viewingUser && (
        <StoryViewer
          stories={viewingUser.stories}
          username={viewingUser.username}
          isOwn={viewingUser.isOwn}       // ← passed through to viewer
          onClose={() => setViewingUser(null)}
          onDelete={handleDelete}         // ← removes story from feed state
          onViewed={handleViewed}         // ← updates views_count + viewed_by_me
        />
      )}

      {uploading && (
        <StoryUpload
          onComplete={handleUploadComplete}
          onClose={() => setUploading(false)}
        />
      )}
    </>
  );
}

function StoryEntry({ entry, onClick }) {
  const initials  = (entry.username || '??').slice(0, 2).toUpperCase();
  const ringClass = entry.has_unseen
    ? 'story-ring story-ring--active'
    : 'story-ring story-ring--viewed';

  return (
    <button className="story" onClick={onClick} aria-label={entry.username}>
      <div className={ringClass}>
        <div className="story-avatar" style={{ padding: 0, overflow: 'hidden' }}>
          {entry.avatar
            ? <img
                src={entry.avatar}
                alt={entry.username}
                style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: '50%' }}
              />
            : initials
          }
        </div>
      </div>
      <span className="story-name">{entry.username}</span>
    </button>
  );
}