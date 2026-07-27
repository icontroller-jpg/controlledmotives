/**
 * getDefaultRouteForUserType
 * ---------------------------
 * Where a user lands right after signing up or logging in, based on their
 * account category. Shared between the direct-registration flow (Signup.jsx,
 * which knows userType immediately) and the Google OAuth flow (AuthCallback,
 * which receives user_type + is_new as query params from the backend
 * redirect in google_callback()).
 *
 * Collectors land on the browsable catalogue — that's the fastest path to
 * their actual intent. Artists and galleries land on their own profile,
 * since that's the space they'll build out first (uploads, bio, exhibitions).
 */
export function getDefaultRouteForUserType(userType) {
  switch (userType) {
    case 'collector':
      return '/gallery';
    case 'artist':
    case 'gallery':
      return '/profile';
    default:
      return '/';
  }
}