const http = require('node:http');
const { readFile } = require('node:fs/promises');
const path = require('node:path');
const { loadPyodide } = require('pyodide');

async function loadEngine() {
  const python = await loadPyodide();
  python.FS.writeFile('/ates_bcos_v4_7_1.py', await readFile(path.join(__dirname, 'ates_bcos_v4_7_1.py')));
  python.runPython(`
import sys
import json
sys.path.insert(0, '/')
import ates_bcos_v4_7_1 as engine

def workbench_analyze(raw):
    try:
        return json.dumps({'analysis': engine.advise(json.loads(raw))}, allow_nan=False)
    except ValueError as error:
        return json.dumps({'error': str(error)})
`);
  return python;
}

const assets = {
  '/': ['index.html', 'text/html'],
  '/style.css': ['style.css', 'text/css'],
  '/app.mjs': ['app.mjs', 'text/javascript'],
  '/scenario.mjs': ['scenario.mjs', 'text/javascript'],
};

function respond(res, status, type, body) {
  res.writeHead(status, {
    'Content-Type': `${type}; charset=utf-8`,
    'Allow-Connection-Allowlist-From': '*',
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
  });
  res.end(body);
}

function json(res, status, data) {
  respond(res, status, 'application/json', JSON.stringify(data));
}

function createServer(python) {
  const analyze = python.globals.get('workbench_analyze');
  const sample = python.runPython('json.dumps(engine.SAMPLE, allow_nan=False)');
  const server = http.createServer(async (req, res) => {
    const pathname = req.url.split('?')[0];
    try {
      if (req.method === 'GET' && Object.hasOwn(assets, pathname)) {
        const [file, type] = assets[pathname];
        return respond(res, 200, type, await readFile(path.join(__dirname, file)));
      }
      if (req.method === 'GET' && pathname === '/api/sample') {
        return respond(res, 200, 'application/json', sample);
      }
      if (req.method === 'POST' && pathname === '/api/analyze') {
        if (req.headers['content-type']?.split(';')[0] !== 'application/json') {
          return json(res, 415, { error: 'Content-Type must be application/json.' });
        }
        let length = 0;
        const chunks = [];
        for await (const chunk of req.iterator({ destroyOnReturn: false })) {
          length += chunk.length;
          if (length > 1024 * 1024) {
            req.resume();
            return json(res, 413, { error: 'Project JSON exceeds 1 MiB.' });
          }
          chunks.push(chunk);
        }
        const result = JSON.parse(analyze(Buffer.concat(chunks).toString('utf8')));
        return result.error ? json(res, 422, result) : json(res, 200, result.analysis);
      }
      return json(res, 404, { error: 'Not found.' });
    } catch (error) {
      console.error(error);
      if (!res.headersSent) json(res, 500, { error: 'Python engine execution failed.' });
      else res.destroy();
    }
  });
  server.on('close', () => analyze.destroy());
  return server;
}

if (require.main === module) {
  loadEngine().then(python => {
    const server = createServer(python);
    server.on('error', error => { console.error(error); process.exitCode = 1; });
    server.listen(0, '127.0.0.1', () => {
      console.log(`ATES BCOS | Scenario Workbench: http://127.0.0.1:${server.address().port}/`);
    });
  }).catch(error => { console.error(error); process.exitCode = 1; });
}

module.exports = { loadEngine, createServer };
