import {createPDF} from './pdf.js';
let input='';for await(const chunk of process.stdin)input+=chunk;
process.stdout.write(Buffer.from(createPDF(JSON.parse(input))));
