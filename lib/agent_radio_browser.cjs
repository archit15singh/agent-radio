'use strict';

const [modulePath, executablePath] = process.argv.slice(2);

async function checkLinkedIn() {
  const { chromium } = require(modulePath);
  const browser = await chromium.launch({ executablePath, headless: true, timeout: 5000 });
  try {
    const page = await browser.newPage();
    await page.goto('https://about.linkedin.com/', {
      waitUntil: 'domcontentloaded',
      timeout: 8000,
    });
    const heading = page.getByRole('heading', { name: 'For more information about our company' });
    await heading.waitFor({ timeout: 4000 });
    if (new URL(page.url()).hostname !== 'about.linkedin.com') {
      throw new Error('Unexpected LinkedIn destination');
    }
    process.stdout.write('Brave verified the public About LinkedIn page.');
  } finally {
    await browser.close();
  }
}

checkLinkedIn().catch(error => {
  process.stderr.write(error.message);
  process.exitCode = 1;
});
