const fs = require('fs');
const path = require('path');
const sharp = require('sharp');

const projectDir = path.resolve(__dirname, '..');
const assetsDir = path.join(projectDir, 'assets');
fs.mkdirSync(assetsDir, { recursive: true });

const logoSvg = fs.readFileSync(path.join(assetsDir, 'logo.svg'), 'utf8');

async function render(name, size, options = {}) {
  const input =
    options.sourceSvg ??
    logoSvg
      .replace(
        '<svg xmlns="http://www.w3.org/2000/svg"',
        `<svg xmlns="http://www.w3.org/2000/svg"`,
      );
  let pipeline = sharp(Buffer.from(input))
    .resize(size, size)
    .png();
  if (options.flatten) {
    pipeline = pipeline.flatten({ background: '#050505' });
  }
  await pipeline.toFile(path.join(assetsDir, name));
}

async function main() {
  const iconSvg = `
    <svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
      <rect width="1024" height="1024" fill="#050505"/>
      ${logoSvg
        .replace(/<svg[^>]*>/, '')
        .replace('</svg>', '')}
    </svg>`;
  await render('icon.png', 1024, { sourceSvg: iconSvg, flatten: true });

  await render('adaptive-icon.png', 1024);

  await render('splash-icon.png', 1024);

  await render('favicon.png', 48);

  const notificationSvg = `
    <svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 1024 1024">
      <ellipse cx="438" cy="702" rx="170" ry="116" fill="#FFFFFF" transform="rotate(-14 438 702)"/>
      <path d="M608 654 V310 C608 278 632 254 664 254 H760" fill="none" stroke="#FFFFFF" stroke-width="104" stroke-linecap="round" stroke-linejoin="round"/>
      <ellipse cx="694" cy="254" rx="112" ry="72" fill="#FFFFFF" transform="rotate(-8 694 254)"/>
    </svg>`;
  await render('notification-icon.png', 96, { sourceSvg: notificationSvg });

  for (const file of ['icon.png', 'adaptive-icon.png', 'splash-icon.png', 'favicon.png', 'notification-icon.png']) {
    const info = await sharp(path.join(assetsDir, file)).metadata();
    console.log(`${file}: ${info.width}x${info.height}, channels=${info.channels}, alpha=${info.hasAlpha}`);
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
