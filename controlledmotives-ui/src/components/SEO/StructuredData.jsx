/**
 * StructuredData.jsx
 * -------------------
 * Reusable JSON-LD injector for per-page schema (works with plain React, Vite, Next.js, etc.)
 *
 * NOTE: Organization, Brand, OnlineStore, and WebSite schema live sitewide in
 * index.html as a single connected @graph — they are NOT duplicated here.
 * This file only handles page-specific schema (artworks, artists,
 * breadcrumbs, category/collection lists), and where a page needs to
 * reference the org/brand, it does so via the same stable @id's declared
 * in index.html rather than re-declaring an inline Organization object.
 *
 * USAGE:
 * Drop <SchemaMarkup data={yourSchemaObject} /> anywhere in a page component.
 * It renders a <script type="application/ld+json"> tag with your data.
 */

import React from 'react';

const ORG_ID = 'https://controlledmotives.com/#organization';

export function SchemaMarkup({ data }) {
  return (
    <script
      type="application/ld+json"
      dangerouslySetInnerHTML={{ __html: JSON.stringify(data) }}
    />
  );
}

// ── Shared artist resolution helper (mirrors the one in CollectorCard.jsx) ──
function resolveArtistForSchema(artist) {
  if (!artist) return { username: null, displayName: 'Unknown Artist' };
  if (typeof artist === 'object') {
    const username = artist.username || null;
    const displayName =
      [artist.first_name, artist.last_name].filter(Boolean).join(' ') ||
      artist.username ||
      'Unknown Artist';
    return { username, displayName };
  }
  return { username: artist, displayName: artist };
}

/* ============================================================
   1. VISUALARTWORK + PRODUCT SCHEMA — physical/NFT artwork pages
   Takes the RAW artwork object as it comes out of your API
   (same shape used in CollectorCard.jsx) — no need to remap fields.

   NOTE: only call this when artwork.exhibition_title is falsy.
   Use buildExhibitionSchema() instead when isExhibition is true —
   an exhibition is an Event, not a Product, and mislabeling it
   is bad structured data that can hurt trust with Google.
   ============================================================ */
export function buildArtworkSchema(artwork, pageUrl) {
  const {
    title, artist, price, is_nft, blockchain,
    art_type, category, description, curator_note,
    edition_total, edition_number, mint_date,
    is_for_sale, image_url, images,
  } = artwork;

  const { username, displayName } = resolveArtistForSchema(artist);
  const artType = art_type
    ? art_type.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())
    : category || 'Artwork';

  const allImages = Array.isArray(images) && images.length > 0
    ? images.slice().sort((a, b) => (a.order ?? 0) - (b.order ?? 0)).map(i => i.image_url)
    : image_url ? [image_url] : [];

  // Availability mapping — mirrors the isSold/isForSale/inquiry logic in
  // CollectorCard.jsx so the schema never disagrees with what's on the page:
  //   is_for_sale === true             -> genuinely purchasable now (InStock)
  //   is_for_sale === false + a price  -> was priced, now off-market. This is
  //     a one-off/edition artwork, not restocking inventory, so SoldOut is
  //     the accurate schema.org value here (not the generic OutOfStock).
  //   is_for_sale === true + no price  -> price-on-request / inquiry-only.
  //     No Offer is emitted at all (see the `price ?` guard below) rather
  //     than inventing a price or a misleading availability state.
  const availability = is_for_sale
    ? 'https://schema.org/InStock'
    : 'https://schema.org/SoldOut';

  return {
    "@context": "https://schema.org",
    "@type": ["VisualArtwork", "Product"],
    "name": title || "Untitled",
    "image": allImages,
    "description": description || curator_note || undefined,
    "creator": {
      "@type": "Person",
      "name": displayName,
      "url": username ? `https://controlledmotives.com/profile/${username}` : undefined
    },
    "dateCreated": mint_date || undefined,
    "artMedium": artType,
    "additionalProperty": is_nft ? [{
      "@type": "PropertyValue",
      "name": "Blockchain",
      "value": blockchain || "other"
    }] : undefined,
    "url": pageUrl,
    ...(edition_total && edition_number ? {
      "inventoryLevel": { "@type": "QuantitativeValue", "value": edition_total - edition_number }
    } : {}),
    "offers": price ? {
      "@type": "Offer",
      "url": pageUrl,
      "priceCurrency": "USD",
      "price": price,
      "availability": availability,
      "itemCondition": "https://schema.org/NewCondition",
      // Reference the sitewide Organization instead of declaring a second,
      // disconnected "Controlled Motives" Organization node per artwork.
      "seller": { "@id": ORG_ID }
    } : undefined
  };
}

/* ============================================================
   1b. EVENT SCHEMA — exhibitions, art fairs, pop-ups, curated shows
   Use when artwork.exhibition_title is truthy (isExhibition === true
   in your CollectorCard logic). This is what lets an exhibition show
   up correctly in Google's event search / "Things to do" surfaces.
   ============================================================ */
export function buildExhibitionSchema(artwork, pageUrl) {
  const {
    exhibition_title, title, exhibition_type, curator,
    venue, city, exhibition_start, exhibition_end,
    press_note, admission, price, artist_count, image_url, images,
  } = artwork;

  const allImages = Array.isArray(images) && images.length > 0
    ? images.slice().sort((a, b) => (a.order ?? 0) - (b.order ?? 0)).map(i => i.image_url)
    : image_url ? [image_url] : [];

  const EVENT_TYPE_MAP = {
    solo: "ExhibitionEvent", group: "ExhibitionEvent", curated: "ExhibitionEvent",
    art_fair: "Event", pop_up: "Event", virtual: "Event",
    permanent: "ExhibitionEvent", auction: "SaleEvent"
  };

  return {
    "@context": "https://schema.org",
    "@type": EVENT_TYPE_MAP[exhibition_type] || "ExhibitionEvent",
    "name": exhibition_title || title,
    "description": press_note || undefined,
    "startDate": exhibition_start || undefined,
    "endDate": exhibition_end || undefined,
    "image": allImages,
    "url": pageUrl,
    "location": (venue || city) ? {
      "@type": "Place",
      "name": venue || city,
      "address": city || undefined
    } : undefined,
    // Reference the sitewide Organization instead of an inline duplicate.
    "organizer": curator ? { "@type": "Person", "name": curator } : { "@id": ORG_ID },
    "performer": artist_count ? {
      "@type": "Organization", "name": `${artist_count} featured artists`
    } : undefined,
    "offers": (admission !== 'free' && price) ? {
      "@type": "Offer",
      "url": pageUrl,
      "priceCurrency": "USD",
      "price": price,
      "availability": "https://schema.org/InStock"
    } : admission === 'free' ? {
      "@type": "Offer",
      "price": "0",
      "priceCurrency": "USD"
    } : undefined
  };
}

/* ============================================================
   1c. CATALOGUE ARTWORK SCHEMA — /artwork/:id pages, sourced from
   the external catalogue API (Art Institute of Chicago, The Met,
   and Controlled Motives' own uploads via source: 'cma'). This is
   a different shape from buildArtworkSchema(): `artist` is a plain
   attribution string, not a CM user account, and there's no
   is_for_sale flag.

   SAFETY RULE: never emit an Offer for museum-sourced works. A
   `price` field can appear on 'aic'/'met' items due to an upstream
   data bug — even once that's fixed, only 'cma' (Controlled
   Motives' own catalogue) is treated as sellable. This guard stays
   in place regardless of whether the data bug gets fixed, since a
   false Offer attributing a museum-held work to Controlled Motives
   as seller is exactly the kind of unsupported claim to avoid.
   ============================================================ */
const SELLABLE_SOURCES = new Set(['cma']);

export function buildCatalogueArtworkSchema(artwork, pageUrl) {
  const { title, artist, date, medium, category, image_url, price, source } = artwork;

  // `artist` is a plain string here (e.g. "Vincent van Gogh" for museum
  // pieces). Never build a /profile/{artist} link from it — museum
  // attributions aren't CM user accounts, and that link would 404.
  const isSellable = SELLABLE_SOURCES.has(source);

  return {
    "@context": "https://schema.org",
    "@type": "VisualArtwork",
    "name": title || "Untitled",
    "image": image_url ? [image_url] : undefined,
    "creator": artist ? { "@type": "Person", "name": artist } : undefined,
    "dateCreated": date || undefined,
    "artMedium": medium || category || undefined,
    "url": pageUrl,
    "offers": (isSellable && price) ? {
      "@type": "Offer",
      "url": pageUrl,
      "priceCurrency": "USD",
      "price": price,
      "availability": "https://schema.org/InStock",
      "itemCondition": "https://schema.org/NewCondition",
      "seller": { "@id": ORG_ID }
    } : undefined
  };
}

/* ============================================================
   2. BREADCRUMB SCHEMA — every non-homepage page
   Shows the page hierarchy in search results (e.g.
   "Home > Paintings > Abstract > [Artwork Title]")
   ============================================================ */
export function buildBreadcrumbSchema(crumbs) {
  // crumbs = [{ name: "Home", url: "https://..." }, { name: "Paintings", url: "https://..." }, ...]
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    "itemListElement": crumbs.map((crumb, index) => ({
      "@type": "ListItem",
      "position": index + 1,
      "name": crumb.name,
      "item": crumb.url
    }))
  };
}

/* ============================================================
   3. PERSON SCHEMA — every artist profile page
   Helps individual artists become searchable entities themselves.

   pageUrl now matches the real route in App.jsx (profile/:username) —
   it previously pointed at /artists/{slug}, which doesn't exist as a
   route, so the schema's own "url" field was pointing at a 404.
   ============================================================ */
export function buildArtistSchema({ name, bio, imageUrl, username, pageUrl, sameAs = [] }) {
  const resolvedUrl = pageUrl || (username ? `https://controlledmotives.com/profile/${username}` : undefined);
  return {
    "@context": "https://schema.org",
    "@type": "Person",
    "name": name,
    "description": bio,
    "image": imageUrl,
    "url": resolvedUrl,
    "sameAs": sameAs, // artist's own Instagram, website, etc. if available — never the org's
    "jobTitle": "Artist",
    // "affiliation", not "worksFor" — artists are represented/featured on
    // Controlled Motives, not employed by it, so this avoids implying a
    // relationship that isn't true.
    "affiliation": { "@id": ORG_ID }
  };
}

/* ============================================================
   3b. ART GALLERY SCHEMA — gallery profile pages
   ViewProfile.jsx renders two different entity types (artist vs.
   gallery) through one component. Person is the wrong type for a
   gallery — ArtGallery is the correct schema.org type (a Store/
   LocalBusiness subtype). `memberOf` is only set when `verified`
   is true, matching the "Verified Gallery" badge the page itself
   already shows — this reflects a relationship the UI already
   asserts, rather than adding one that isn't there.
   ============================================================ */
export function buildGallerySchema({ name, bio, imageUrl, city, pageUrl, verified = false }) {
  return {
    "@context": "https://schema.org",
    "@type": "ArtGallery",
    "name": name,
    "description": bio || undefined,
    "image": imageUrl || undefined,
    "url": pageUrl,
    "address": city ? { "@type": "PostalAddress", "addressLocality": city } : undefined,
    ...(verified ? { "memberOf": { "@id": ORG_ID } } : {})
  };
}

/* ============================================================
   4. ITEMLIST SCHEMA — category/collection pages
   e.g. "Abstract Paintings" or "Featured Sculptures" pages,
   tells Google this page is a curated list of items.
   ============================================================ */
export function buildItemListSchema({ listName, items }) {
  // items = [{ name, url, imageUrl }, ...]
  return {
    "@context": "https://schema.org",
    "@type": "ItemList",
    "name": listName,
    "itemListElement": items.map((item, index) => ({
      "@type": "ListItem",
      "position": index + 1,
      "url": item.url,
      "name": item.name,
      "image": item.imageUrl
    }))
  };
}