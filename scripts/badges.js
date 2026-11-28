const fs = require('fs');
const path = require('path');

const inputDir = '.lighthouseci';
const outputDir = 'badge-data';

fs.mkdirSync(outputDir, { recursive: true });

function badge(name, label, message, color) {
  fs.writeFileSync(
    path.join(outputDir, `${name}.json`),
    JSON.stringify({
      schemaVersion: 1,
      label,
      message,
      color
    }, null, 2)
  );
}

const metrics = [
  ['performance', 'Performance'],
  ['accessibility', 'Accessibility'],
  ['best-practices', 'Best Practices'],
  ['seo', 'SEO']
];

// lhci's "filesystem" upload writes one <url>-<date>.report.json per run
const files = fs.existsSync(inputDir)
  ? fs.readdirSync(inputDir).filter(file => file.endsWith('.report.json'))
  : [];

if (!files.length) {
  // under the same file names as usual, so that the README badges say it
  for (const [key, label] of metrics) badge(key, label, 'no report', 'lightgrey');
  console.log(`No Lighthouse report in ${inputDir}.`);
  process.exit(0);
}

const reports = files.map(file =>
  JSON.parse(fs.readFileSync(path.join(inputDir, file)))
);

for (const [key, label] of metrics) {
  const scores = reports
    .map(r => r.categories?.[key]?.score)   // each file is the Lighthouse result itself
    .filter(score => typeof score === 'number');

  if (!scores.length) continue;

  const average = Math.round(
    scores.reduce((a, b) => a + b, 0) /
    scores.length * 100
  );

  const color =
    average >= 90 ? 'brightgreen' :
    average >= 70 ? 'yellow' : 'red';

  badge(key, label, `${average}/100`, color);
}

console.log(`Processed ${reports.length} Lighthouse reports.`);
