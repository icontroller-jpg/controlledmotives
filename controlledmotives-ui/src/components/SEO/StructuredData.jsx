/**
 * StructuredData.jsx
 * -------------------
 * Reusable JSON-LD injector for per-page schema (works with plain React, Vite, Next.js, etc.)
 *
 * NOTE: Organization and WebSite schema now live sitewide in index.html —
 * they are NOT duplicated here. This file only handles page-specific schema:
 * artworks, artists, breadcrumbs, and category/collection lists.
 *
 * USAGE:
 * Drop <SchemaMarkup data={yourSchemaObject} /> anywhere in a page component.
 * It renders a <script type="application/ld+json"> tag with your data.
 */

import React from 'react';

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

  const availability = (!is_for_sale && price)
    ? "https://schema.org/OutOfStock"   // sold
    : is_for_sale
      ? "https://schema.org/InStock"
      : "https://schema.org/OutOfStock"; // not for sale / inquiry-only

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
      "seller": { "@type": "Organization", "name": "Controlled Motives" }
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
    "organizer": curator ? { "@type": "Person", "name": curator } : {
      "@type": "Organization", "name": "Controlled Motives"
    },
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
   ============================================================ */
export function buildArtistSchema({ name, bio, imageUrl, pageUrl, sameAs = [] }) {
  return {
    "@context": "https://schema.org",
    "@type": "Person",
    "name": name,
    "description": bio,
    "image": imageUrl,
    "url": pageUrl,
    "sameAs": sameAs, // artist's own Instagram, website, etc. if available
    "jobTitle": "Artist"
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


import { useParams, useLocation } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { SchemaMarkup, buildArtworkSchema, buildExhibitionSchema, buildBreadcrumbSchema } from './StructuredData';

function ArtworkDetailPage() {
  const { id } = useParams();
  const location = useLocation();
  const [artwork, setArtwork] = useState(location.state?.artwork || null);

  useEffect(() => {
    if (!artwork) {
      // IMPORTANT: this fetch path is what Googlebot actually hits —
      // it never carries React Router state. If this endpoint doesn't
      // exist yet, the page has NO schema (and arguably no content)
      // for any crawler or shared link. Replace with your real endpoint.
      fetch(`${import.meta.env.REACT_APP_API_URL}/api/artworks/${id}/`)
        .then(res => res.json())
        .then(setArtwork)
        .catch(console.error);
    }
  }, [id, artwork]);

  if (!artwork) return <div>Loading...</div>;

  const isExhibition = !!artwork.exhibition_title;
  const pageUrl = `https://controlledmotives.com/artwork/${artwork.id}`;

  const schema = isExhibition
    ? buildExhibitionSchema(artwork, pageUrl)
    : buildArtworkSchema(artwork, pageUrl);

  const breadcrumbSchema = buildBreadcrumbSchema([
    { name: "Home", url: "https://controlledmotives.com" },
    { name: isExhibition ? "Exhibitions" : "Art", url: `https://controlledmotives.com/${isExhibition ? 'exhibitions' : 'art'}` },
    { name: artwork.exhibition_title || artwork.title, url: pageUrl }
  ]);

  return (
    <>
      <SchemaMarkup data={schema} />
      <SchemaMarkup data={breadcrumbSchema} />
      {/* rest of your page JSX — likely reuses the Modal layout from CollectorCard.jsx */}
    </>
  );
}


import { SchemaMarkup, buildArtistSchema } from './StructuredData';

function ArtistPage({ artist }) {
  const artistSchema = buildArtistSchema({
    name: artist.name,
    bio: artist.bio,
    imageUrl: artist.imageUrl,
    pageUrl: `https://controlledmotives.com/artists/${artist.slug}`,
    sameAs: artist.socialLinks || []
  });

  return (
    <>
      <SchemaMarkup data={artistSchema} />
      {/* rest of your page JSX */}
    </>
  );
}


import { SchemaMarkup, buildItemListSchema, buildBreadcrumbSchema } from './StructuredData';

function CategoryPage({ categoryName, artworks }) {
  const itemListSchema = buildItemListSchema({
    listName: categoryName,
    items: artworks.map(a => ({
      name: a.title,
      url: `https://controlledmotives.com/art/${a.slug}`,
      imageUrl: a.imageUrl
    }))
  });

  const breadcrumbSchema = buildBreadcrumbSchema([
    { name: "Home", url: "https://controlledmotives.com" },
    { name: categoryName, url: `https://controlledmotives.com/${categoryName.toLowerCase()}` }
  ]);

  return (
    <>
      <SchemaMarkup data={itemListSchema} />
      <SchemaMarkup data={breadcrumbSchema} />
      {/* rest of your page JSX */}
    </>
  );
}
