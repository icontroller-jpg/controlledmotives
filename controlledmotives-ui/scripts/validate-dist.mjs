import fs from 'node:fs';
import path from 'node:path';

const dist = path.resolve('dist');
const requiredPages = ['index.html', 'private.html'];

function fail(message) {
  console.error(`BUILD VALIDATION FAILED: ${message}`);
  process.exit(1);
}

if (!fs.existsSync(dist)) {
  fail('dist directory does not exist');
}

for (const page of requiredPages) {
  const pagePath = path.join(dist, page);

  if (!fs.existsSync(pagePath)) {
    fail(`Missing ${page}`);
  }

  const html = fs.readFileSync(pagePath, 'utf8');

  const references = [
    ...html.matchAll(/(?:src|href)=["']([^"']+)["']/g),
  ];

  for (const [, reference] of references) {
    if (!reference.startsWith('/assets/')) continue;

    const assetPath = path.join(
      dist,
      reference.replace(/^\/+/, '')
    );

    if (!fs.existsSync(assetPath)) {
      fail(`${page} references missing asset: ${reference}`);
    }
  }

  console.log(`PASS: ${page}`);
}

const assetsDirectory = path.join(dist, 'assets');

if (!fs.existsSync(assetsDirectory)) {
  fail('assets directory is missing');
}

const assets = fs.readdirSync(assetsDirectory);

const jsFiles = assets.filter(file => file.endsWith('.js'));
const cssFiles = assets.filter(file => file.endsWith('.css'));

if (!jsFiles.length || !cssFiles.length) {
  fail('Expected JavaScript and CSS bundles');
}

for (const file of [...jsFiles, ...cssFiles]) {
  if (!/-[A-Za-z0-9_-]{8,}\.(js|css)$/.test(file)) {
    fail(`Asset does not have a content hash: ${file}`);
  }
}

if (!fs.existsSync(path.join(dist, '_headers'))) {
  fail('Cloudflare _headers file is missing from dist');
}

console.log(`PASS: ${jsFiles.length} JavaScript bundles`);
console.log(`PASS: ${cssFiles.length} CSS bundles`);
console.log('PASS: hashed filenames');
console.log('PASS: Cloudflare cache headers');
console.log('ALL FRONTEND BUILD CHECKS PASSED');
