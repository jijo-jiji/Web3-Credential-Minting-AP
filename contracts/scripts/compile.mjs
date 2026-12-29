// Compiles src/ImmutalSeal.sol with the pinned solc-js and OpenZeppelin, and writes
// abi/ImmutalSeal.json (ABI only: what Django needs) and build/ImmutalSeal.json (ABI and
// bytecode: what the tests deploy). Settings match the Remix deploy steps in README.md,
// so the Sepolia Etherscan source verification sees the same bytecode.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const solc = require('solc');
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const source = 'src/ImmutalSeal.sol';

export const SETTINGS = { optimizer: { enabled: true, runs: 200 }, evmVersion: 'cancun' };

const input = {
  language: 'Solidity',
  sources: { [source]: { content: readFileSync(join(root, source), 'utf8') } },
  settings: { ...SETTINGS, outputSelection: { '*': { '*': ['abi', 'evm.bytecode.object'] } } },
};

function findImports(path) {
  try {
    return { contents: readFileSync(require.resolve(path), 'utf8') };
  } catch {
    return { error: `not found: ${path}` };
  }
}

const output = JSON.parse(solc.compile(JSON.stringify(input), { import: findImports }));
const errors = (output.errors ?? []).filter(e => e.severity === 'error');
for (const e of output.errors ?? []) console.error(e.formattedMessage);
if (errors.length) process.exit(1);

const contract = output.contracts[source].ImmutalSeal;
mkdirSync(join(root, 'abi'), { recursive: true });
mkdirSync(join(root, 'build'), { recursive: true });
writeFileSync(join(root, 'abi/ImmutalSeal.json'), JSON.stringify(contract.abi, null, 2) + '\n');
writeFileSync(join(root, 'build/ImmutalSeal.json'), JSON.stringify({
  compiler: solc.version(), settings: SETTINGS, abi: contract.abi, bytecode: '0x' + contract.evm.bytecode.object,
}, null, 2) + '\n');
console.log(`compiled with solc ${solc.version()}: abi/ImmutalSeal.json, build/ImmutalSeal.json`);
