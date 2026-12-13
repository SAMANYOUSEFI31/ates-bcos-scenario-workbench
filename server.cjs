const http = require('node:http');
const { readFile } = require('node:fs/promises');
const path = require('node:path');
const { loadPyodide } = require('pyodide');

const ENGINE_FILE = 'ates_bcos_v5_4.py';
const ENGINE_MODULE = 'ates_bcos_v5_4';

async function loadEngine() {
  const python = await loadPyodide();
  python.FS.writeFile(`/${ENGINE_FILE}`, await readFile(path.join(__dirname, ENGINE_FILE)));
  python.runPython(`
import sys
import json
sys.path.insert(0, '/')
import ${ENGINE_MODULE} as engine

def _wrap(fn):
    try:
        return json.dumps(fn(), allow_nan=False)
    except (ValueError, TypeError) as error:
        return json.dumps({'error': str(error)})

def workbench_analyze(raw):
    return _wrap(lambda: {'analysis': engine.advise(json.loads(raw))})

def workbench_stamp(raw):
    def run():
        data = json.loads(raw)
        stamped = engine.stamp_project_dict(data, engine.advise(data))
        return {'project': stamped, 'analysis': engine.advise(stamped)}
    return _wrap(run)

def workbench_rethreshold(raw):
    def run():
        stamped, out = engine.rethreshold_and_stamp_project_dict(json.loads(raw))
        return {'project': stamped, 'analysis': out}
    return _wrap(run)

def workbench_info():
    return json.dumps({
        'title': engine.__doc__.splitlines()[0],
        'file': '${ENGINE_FILE}',
        'template': engine.EMPTY_TEMPLATE,
    }, allow_nan=False)
`);
  return python;
}

const assets = {
  '/': ['index.html', 'text/html'],
  '/style.css': ['style.css', 'text/css'],
  '/app.mjs': ['app.mjs', 'text/javascript'],
  '/ui.mjs': ['ui.mjs', 'text/javascript'],
  '/forms.mjs': ['forms.mjs', 'text/javascript'],
  '/views.mjs': ['views.mjs', 'text/javascript'],
  '/charts.mjs': ['charts.mjs', 'text/javascript'],
  '/vocab.mjs': ['vocab.mjs', 'text/javascript'],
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

async function readBody(req) {
  let length = 0;
  const chunks = [];
  for await (const chunk of req.iterator({ destroyOnReturn: false })) {
    length += chunk.length;
    if (length > 4 * 1024 * 1024) {
      req.resume();
      return null;
    }
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString('utf8');
}

function createServer(python) {
  const handlers = {
    '/api/analyze': python.globals.get('workbench_analyze'),
    '/api/stamp': python.globals.get('workbench_stamp'),
    '/api/rethreshold': python.globals.get('workbench_rethreshold'),
  };
  const info = python.globals.get('workbench_info')();
  const server = http.createServer(async (req, res) => {
    const pathname = req.url.split('?')[0];
    try {
      if (req.method === 'GET' && Object.hasOwn(assets, pathname)) {
        const [file, type] = assets[pathname];
        return respond(res, 200, type, await readFile(path.join(__dirname, file)));
      }
      if (req.method === 'GET' && pathname === '/api/engine') {
        return respond(res, 200, 'application/json', info);
      }
      if (req.method === 'POST' && Object.hasOwn(handlers, pathname)) {
        if (req.headers['content-type']?.split(';')[0] !== 'application/json') {
          return json(res, 415, { error: 'Content-Type must be application/json.' });
        }
        const body = await readBody(req);
        if (body == null) return json(res, 413, { error: 'Project JSON exceeds 4 MiB.' });
        const result = JSON.parse(handlers[pathname](body));
        if (result.error) return json(res, 422, result);
        return json(res, 200, pathname === '/api/analyze' ? result.analysis : result);
      }
      return json(res, 404, { error: 'Not found.' });
    } catch (error) {
      console.error(error);
      if (!res.headersSent) json(res, 500, { error: 'Python engine execution failed.' });
      else res.destroy();
    }
  });
  server.on('close', () => Object.values(handlers).forEach(handler => handler.destroy()));
  return server;
}

if (require.main === module) {
  loadEngine().then(python => {
    const server = createServer(python);
    const explicitPort = process.env.PORT !== undefined;
    let port = explicitPort ? Number(process.env.PORT) || 0 : 4173;
    let retries = 0;
    server.on('error', error => {
      if (!explicitPort && error.code === 'EADDRINUSE' && retries < 10) {
        retries += 1;
        port += 1;
        server.listen(port, '127.0.0.1');
        return;
      }
      console.error(error);
      process.exitCode = 1;
    });
    server.listen(port, '127.0.0.1', () => {
      console.log(`ATES BCOS | Scenario Workbench: http://127.0.0.1:${server.address().port}/`);
    });
  }).catch(error => { console.error(error); process.exitCode = 1; });
}

module.exports = { loadEngine, createServer };
