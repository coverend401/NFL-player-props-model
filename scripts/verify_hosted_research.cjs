/* Bounded, credential-free-output acceptance test for the existing research app. */
const fs = require('node:fs');
const path = require('node:path');
const HOST = 'https://nfl-props-research.streamlit.app';

async function verifyBookmakerQuotes(view, report) {
  const caption = view.getByTestId('stCaptionContainer').filter({hasText: /[1-9][0-9]* genuine quote sides/});
  await caption.first().waitFor({timeout: 90000});
  const count = (await caption.first().innerText()).match(/^([0-9]+) genuine quote sides/);
  if (!count || Number(count[1]) < 1) throw new Error('BOOKMAKER_QUOTES_NOT_VISIBLE');
  report.bookmaker_quote_sides_visible = Number(count[1]);
  // The caption arrives before Streamlit's lazy-loaded dataframe component.
  // Require the real table to become visible; an immediate count races its mount.
  report.stage = 'workspace:Market Intelligence:quote_table';
  await view.getByTestId('stDataFrame').first().waitFor({state: 'visible', timeout: 90000});
}

async function findAppFrame(page, baseUrl, timeout = 90000, wakeState = {clicks: 0}) {
  const origin = new URL(baseUrl).origin;
  if (new URL(page.url()).origin !== origin) throw new Error('UNEXPECTED_AUTH_REDIRECT');
  let deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    if (new URL(page.url()).origin !== origin) throw new Error('UNEXPECTED_AUTH_REDIRECT');
    const matches = [];
    for (const frame of typeof page.frames === 'function' ? page.frames() : [page]) {
      let approved = false;
      try { approved = new URL(frame.url()).origin === origin; } catch (_) {}
      if (!approved) continue; // Never inspect or authenticate an unapproved frame.
      const field = frame.getByLabel('Research preview password', {exact: true});
      if (await field.count() === 1 && await field.isVisible()) matches.push(frame);
      // Community Cloud sleeps independently of release validity. Only wake the
      // already approved research origin, at most once across both attempts,
      // before any password is submitted. Never authenticate a hosting frame.
      if (!wakeState.clicks && typeof frame.getByRole === 'function') {
        const button = frame.getByRole('button', {name: /^(?:Yes,\s*get this app back up!?|Wake(?: up| app| it up)!?)$/i});
        if (await button.count() === 1 && await button.isVisible()) {
          const text = await frame.locator('body').innerText();
          if (/has gone to sleep|app is sleeping|get this app back up/i.test(text)) {
            if (new URL(page.url()).origin !== origin || new URL(frame.url()).origin !== origin) throw new Error('UNEXPECTED_AUTH_REDIRECT');
            wakeState.clicks = 1;
            await button.click();
            deadline = Math.max(deadline, Date.now() + 180000);
          }
        }
      }

    }
    if (matches.length > 1) throw new Error('AMBIGUOUS_AUTH_FRAME');
    if (matches.length === 1) return matches[0];
    await new Promise(resolve => setTimeout(resolve, 500)); // DOM readiness only; no API polling.
  }
  const error = new Error('Research form not ready'); error.name = 'TimeoutError'; throw error;
}

async function verify({browserType, password, release, output, baseUrl = HOST, expectedCommit = '', requireQuotes = false}) {
  const report = {schema: 1, release_id: release.release_id, host: baseUrl,
    status: 'UNVERIFIED', code: 'PASSWORD_NOT_CONFIGURED', attempts: 0};
  const save = () => {
    report.checked_at = new Date().toISOString();
    fs.writeFileSync(output, JSON.stringify(report, null, 2) + '\n', {mode: 0o600});
  };
  if (!password) { save(); return report; }
  // A localhost URL is available only to tests. Never send the configured host
  // credential to an arbitrary URL, redirected login page or third-party frame.
  if (baseUrl !== HOST && !/^http:\/\/127\.0\.0\.1:\d+$/.test(baseUrl)) throw new Error('UNAPPROVED_HOST');
  let browser;
  const wakeState = {clicks: 0};
  try {
    browser = await browserType.launch({headless: true});
    const browserVersion = typeof browser.version === 'function' ? browser.version() : '';
    report.browser_version = /^\d+(\.\d+){1,3}$/.test(browserVersion) ? browserVersion : 'unavailable';
    for (let attempt = 1; attempt <= 2; attempt++) {
      report.attempts = attempt;
      report.stage = 'navigation';
      delete report.selection_storage_in_app;
      delete report.deployed_commit;
      const context = await browser.newContext({viewport: {width: 390, height: 844}});
      const page = await context.newPage();
      let view = page;
      page.setDefaultTimeout(15000);
      const frontend = {script_responses: [], failed_resources: [], page_error_types: [], mime_error: false, cors_error: false};
      report.frontend = frontend;
      if (typeof page.on === 'function') {
        page.on('response', response => {
          if (response.request().resourceType() !== 'script' || frontend.script_responses.length >= 16) return;
          const mime = response.headers()['content-type'] || '';
          frontend.script_responses.push({status: response.status(), same_origin: new URL(response.url()).origin === new URL(baseUrl).origin,
            mime: mime.includes('javascript') ? 'JAVASCRIPT' : mime.includes('text/html') ? 'HTML' : 'OTHER'});
        });
        page.on('requestfailed', request => {
          if (frontend.failed_resources.length >= 16) return;
          const error = (request.failure() || {}).errorText || '';
          const known = ['ERR_ABORTED','ERR_CERT_AUTHORITY_INVALID','ERR_CONNECTION_RESET','ERR_CONNECTION_CLOSED','ERR_FAILED','ERR_TUNNEL_CONNECTION_FAILED','ERR_BLOCKED_BY_CLIENT','ERR_NAME_NOT_RESOLVED','ERR_CONNECTION_TIMED_OUT'];
          frontend.failed_resources.push({type: request.resourceType(), same_origin: new URL(request.url()).origin === new URL(baseUrl).origin,
            code: known.find(code => error.includes(code)) || 'OTHER_NETWORK_FAILURE'});
        });
        page.on('pageerror', error => {
          if (frontend.page_error_types.length < 5) frontend.page_error_types.push(['TypeError','ReferenceError','SyntaxError','RangeError'].includes(error.name) ? error.name : 'Error');
        });
        page.on('console', message => {
          if (message.type() !== 'error') return;
          const text = message.text();
          frontend.mime_error ||= /MIME type|module script/i.test(text);
          frontend.cors_error ||= /CORS policy/i.test(text);
        });
      }
      try {
        const response = await page.goto(baseUrl, {timeout: 45000, waitUntil: 'domcontentloaded'});
        report.http_status = response ? response.status() : null;
        report.stage = 'password_field';
        if (new URL(page.url()).origin !== new URL(baseUrl).origin) throw new Error('UNEXPECTED_AUTH_REDIRECT');
        view = await findAppFrame(page, baseUrl, 90000, wakeState);
        report.embedded_app = typeof page.mainFrame === 'function' && view !== page.mainFrame();
        report.app_frame_origin_matches = new URL(view.url()).origin === new URL(baseUrl).origin;
        const field = view.getByLabel('Research preview password', {exact: true});
        await field.waitFor({timeout: 90000});
        if (new URL(page.url()).origin !== new URL(baseUrl).origin || new URL(view.url()).origin !== new URL(baseUrl).origin) throw new Error('UNEXPECTED_AUTH_REDIRECT');
        await field.fill(password);
        if (new URL(page.url()).origin !== new URL(baseUrl).origin || new URL(view.url()).origin !== new URL(baseUrl).origin) throw new Error('UNEXPECTED_AUTH_REDIRECT');
        await view.getByRole('button', {name: 'Unlock research preview', exact: true}).click();
        report.stage = 'authenticated_heading';
        report.credentials_submitted = true;
        const heading = view.getByRole('heading', {name: `Week ${release.fixture_slate.week} · NFL research selections`, exact: true});
        await heading.waitFor({timeout: 90000});
        if (!(await view.getByTestId('stCaptionContainer').filter({hasText: release.release_id}).count())) throw new Error('WRONG_RELEASE');
        if (expectedCommit) {
          report.stage = 'deployment_metadata';
          if (!/^[a-f0-9]{40}$/.test(expectedCommit)) throw new Error('WRONG_DEPLOYED_COMMIT');
          const diagnostics = view.getByTestId('stExpander').filter({hasText: 'Authenticated deployment diagnostics'});
          await diagnostics.locator('summary').click();
          const text = await diagnostics.getByTestId('stJson').innerText();
          const commit = text.match(/["']?commit["']?\s*:\s*["']?([a-f0-9]{40})/);
          if (!commit || commit[1] !== expectedCommit) throw new Error('WRONG_DEPLOYED_COMMIT');
          report.deployed_commit = commit[1];
          await diagnostics.locator('summary').click();
        }
        const control = view.getByTestId('stSelectbox').filter({hasText: 'Workspace'});
        const workspaces = ['Top Picks', 'Top 2 by Game', 'Player Intelligence', 'Game Intelligence',
          'Market Intelligence', 'Model Performance', 'Weekly Learning', 'Accumulator Candidate Pool', 'Data & Safety'];
        for (const workspace of workspaces) {
          report.stage = 'workspace:' + workspace;
          await control.scrollIntoViewIfNeeded();
          await control.getByRole('button', {name: 'Open', exact: true}).click();
          await view.getByRole('option', {name: workspace, exact: true}).click();
          await page.waitForTimeout(500);
          await heading.waitFor();
          if (await view.getByTestId('stException').count()) throw new Error('APP_EXCEPTION');
          if (workspace === 'Top Picks') {
            const load = view.getByRole('button', {name: 'Load private frozen selections', exact: true});
            if (await load.count()) {
              const text = await view.locator('body').innerText();
              report.selection_storage_in_app = await load.isDisabled() ? 'NOT_CONFIGURED' :
                text.includes('Initial private journal read failed') || text.includes('Private selection journal unavailable') ? 'READ_FAILED' : 'READ_AVAILABLE';
            } else report.selection_storage_in_app = 'NOT_OBSERVED';
          }
          if (workspace === 'Market Intelligence' && requireQuotes) {
            await verifyBookmakerQuotes(view, report);
          }
          if (workspace === 'Top 2 by Game') {
            for (const game of Object.keys(release.game_kickoffs)) {
              const [away, home] = game.split('_').slice(-2);
              await view.getByRole('heading', {name: `${away} at ${home}`, exact: true}).waitFor();
            }
          }
        }
        report.stage = 'complete';
        report.status = 'PASS'; report.code = 'AUTHENTICATED_RELEASE_VERIFIED';
        report.fixtures = Object.keys(release.game_kickoffs).length;
        report.workspaces = workspaces.length;
        await context.close(); break;
      } catch (error) {
        const text = await view.locator('body').innerText().catch(() => '');
        report.frame_origins = (typeof page.frames === 'function' ? page.frames() : [page]).slice(0, 8).map(frame => {
          try { const u = new URL(frame.url()); return u.origin === new URL(baseUrl).origin || /\.streamlit\.(app|io)$/.test(u.hostname) ? u.origin : 'OTHER_ORIGIN'; } catch (_) { return 'OPAQUE_FRAME'; }
        });
        report.origin_matches = new URL(page.url()).origin === new URL(baseUrl).origin;
        report.page_state = /get this app back up|has gone to sleep|app is sleeping/i.test(text) ? 'STREAMLIT_SLEEPING' :
          /sign in to streamlit|you do not have access|you don't have access/i.test(text) ? 'STREAMLIT_ACCESS_GATE' :
          /error running app|error loading app|app has encountered an error/i.test(text) ? 'HOSTED_STARTUP_ERROR' :
          /Research preview locked/.test(text) ? 'RESEARCH_PASSWORD_NOT_CONFIGURED' :
          /Research preview password/.test(text) ? 'RESEARCH_LOGIN_FORM' :
          text.trim() ? 'UNCLASSIFIED_CONTENT' : 'EMPTY_DOCUMENT';
        const rejected = text.includes('Incorrect research password.');
        const runtimeBlocked = text.includes('SERVING_RUNTIME_MISMATCH') || text.includes('RUNTIME_PACKAGE_MISMATCH') || text.includes('PYTHON_RUNTIME_MISMATCH');
        const admissionBlocked = text.includes('Selected weekly serving release failed admission') || text.includes('Approved Cloud serving release unavailable');
        const allowed = new Set(['UNEXPECTED_AUTH_REDIRECT', 'WRONG_RELEASE', 'APP_EXCEPTION', 'WRONG_DEPLOYED_COMMIT', 'BOOKMAKER_QUOTES_NOT_VISIBLE']);
        report.code = rejected ? 'AUTHENTICATION_REJECTED' : runtimeBlocked ? 'RUNTIME_COMPATIBILITY_BLOCKED' : admissionBlocked ? 'RELEASE_ADMISSION_BLOCKED' : allowed.has(error.message) ? error.message : error.name === 'TimeoutError' ? 'HOST_RENDER_TIMEOUT' : 'HOST_CHECK_FAILED';
        report.status = 'FAIL';
        await context.close();
        if (!['HOST_RENDER_TIMEOUT', 'WRONG_DEPLOYED_COMMIT'].includes(report.code) || attempt === 2) break;
        await new Promise(resolve => setTimeout(resolve, 15000));
      }
    }
  } catch (_) { report.status = 'FAIL'; report.code = 'BROWSER_START_FAILED'; }
  finally { report.research_wake_clicks = wakeState.clicks; if (browser) await browser.close(); save(); }
  return report;
}

function requireUpcoming(release, now = Date.now()) {
  const times = Object.values(release.game_kickoffs || {}).map(value => Date.parse(value));
  if (!times.length || times.some(value => !Number.isFinite(value)) || !times.some(value => value - 3600000 > now)) {
    throw new Error('STALE_RESEARCH_SLATE');
  }
}

module.exports = {verify, HOST, findAppFrame, verifyBookmakerQuotes, requireUpcoming};
if (require.main === module) {
  (async () => {
    const root = process.cwd();
    const pointer = JSON.parse(fs.readFileSync(path.join(root, 'weekly_learning_state/selected_research.json')));
    const directory = path.resolve(root, pointer.path);
    if (!directory.startsWith(path.join(root, 'research_inference_releases') + path.sep)) throw new Error('INVALID_RELEASE_PATH');
    const release = JSON.parse(fs.readFileSync(path.join(directory, 'manifest.json')));
    if (release.release_id !== pointer.release_id) throw new Error('WRONG_RELEASE');
    requireUpcoming(release);
    const {chromium} = require(process.env.NFL_PLAYWRIGHT_ROOT || 'playwright');
    const executable = process.env.NFL_RESEARCH_BROWSER_EXECUTABLE || '';
    if (executable && !['/usr/bin/google-chrome','/usr/bin/google-chrome-stable','/usr/bin/chromium'].includes(executable)) throw new Error('UNAPPROVED_BROWSER_EXECUTABLE');
    const browserType = executable ? {launch: options => chromium.launch({...options, executablePath: executable})} : chromium;
    const report = await verify({browserType, password: process.env.NFL_RESEARCH_APP_PASSWORD,
      release, output: process.argv[2], expectedCommit: process.env.NFL_EXPECTED_RESEARCH_COMMIT || '', requireQuotes: process.env.NFL_REQUIRE_BOOKMAKER_QUOTES === '1'});
    console.log(JSON.stringify(report)); // Only the fixed safe schema above.
    process.exitCode = report.status === 'FAIL' ? 1 : 0;
  })().catch(() => { console.error('Hosted verification could not start; no credentials logged.'); process.exitCode = 1; });
}
