import {COP} from './core.js';
import {logo} from './logo-pdf.js';
const winansi={'€':128,'‘':145,'’':146,'“':147,'”':148,'–':150,'—':151,'•':149,'…':133};
function literal(s){let out='';for(const c of String(s??'').normalize('NFC')){const cp=c.codePointAt(0);let n=winansi[c]??(cp>=32&&cp<=255?cp:63);out+=n===40||n===41||n===92?'\\'+String.fromCharCode(n):n>=127?'\\'+n.toString(8).padStart(3,'0'):String.fromCharCode(n)}return '('+out+')'}
const wrap=(s,n)=>String(s??'').split(/\n/).flatMap(p=>p.match(new RegExp('.{1,'+n+'}(?:\\s|$)|.{1,'+n+'}','g'))||['']).map(s=>s.trim());
const money=n=>COP(n).replaceAll('\u00a0',' ').replaceAll('\u202f',' ');
export function createPDF(account){if(!account.number||account.status==='draft')throw Error('Emite la cuenta antes de generar el PDF.');const pages=[];let commands=[],y=0;const W=595,H=842;
 const text=(x,y,s,size=11,bold=false,color='0.15 0.15 0.12')=>commands.push('BT '+color+' rg /'+(bold?'F2':'F1')+' '+size+' Tf 1 0 0 1 '+x+' '+y+' Tm '+literal(s)+' Tj ET');
 const rule=(x,y,w)=>commands.push('0.84 0.83 0.78 RG 0.7 w '+x+' '+y+' m '+(x+w)+' '+y+' l S');
 const rect=(x,y,w,h,color)=>commands.push(color+' rg '+[x,y,w,h].join(' ')+' re f');
 function begin(){commands=[];rect(0,H-10,W,10,'0.85 0.36 0.19');commands.push('q 150 0 0 '+(150*logo.height/logo.width).toFixed(2)+' 42 773 cm /Logo Do Q');text(42,764,'GESTIÓN COMERCIAL',9,true,'0.05 0.28 0.26');text(382,789,'CUENTA DE COBRO',10,true);text(382,768,account.number,18,true);rule(42,749,511);y=728}
 function end(){rule(42,70,511);text(42,54,'Cuenta de cobro · Documento comercial no equivalente a factura electrónica DIAN',8,false,'0.35 0.35 0.32');text(42,41,'Página '+(pages.length+1),8,false);pages.push(commands.join('\n'))}
 function ensure(need){if(y-need<92){end();begin();return true}return false}
 const paragraph=(s,max=90,size=10,leading=14)=>{for(const line of wrap(s,max)){ensure(leading);text(42,y,line,size);y-=leading}};
 begin();text(42,y,'EMISOR',9,true);text(306,y,'CLIENTE',9,true);y-=18;const a=account.issuer,c=account.client;const left=[a.legal,'Documento: '+a.id,a.address,a.email,a.phone].filter(Boolean).flatMap(s=>wrap(s,35));const right=[c.name,'Documento: '+c.taxId,c.address,c.email,c.phone,c.contact].filter(Boolean).flatMap(s=>wrap(s,35));for(let i=0;i<Math.max(left.length,right.length);i++){ensure(15);if(left[i])text(42,y,left[i],10,i===0);if(right[i])text(306,y,right[i],10,i===0);y-=15}
 y-=12;ensure(45);text(42,y,'Emisión: '+account.date,10,true);text(306,y,'Vencimiento: '+account.due,10,true);y-=28;
 function tableHead(){rect(42,y-4,511,22,'0.94 0.92 0.85');text(49,y+3,'CONCEPTO',9,true);text(324,y+3,'CANT.',9,true);text(386,y+3,'UNITARIO',9,true);text(478,y+3,'TOTAL',9,true);y-=22}
 tableHead();for(const l of account.lines){const desc=wrap(l.desc,43);if(ensure(18+desc.length*14))tableHead();text(324,y,String(l.qty),10);text(386,y,money(l.price),9);text(478,y,money(Math.round(Number(l.qty)*Number(l.price))),9);for(const line of desc){if(ensure(14))tableHead();text(49,y,line,10);y-=14}rule(42,y+4,511);y-=14}
 ensure(75);y-=4;text(340,y,'Subtotal',11);text(463,y,money(account.subtotal),10,true);y-=21;text(340,y,'Descuento',11);text(463,y,money(account.discount),10);y-=23;rect(328,y-8,225,30,'0.05 0.28 0.26');text(340,y+2,'TOTAL COP',11,true,'1 1 1');text(463,y+2,money(account.total),10,true,'1 1 1');y-=35;
 if(a.payment){ensure(35);text(42,y,'FORMA Y DATOS DE PAGO',9,true);y-=17;paragraph(a.payment)}
 if(account.notes){y-=13;ensure(30);text(42,y,'OBSERVACIONES',9,true);y-=17;paragraph(account.notes)}
 if(account.status==='cancelled'||account.status==='paid'){y-=13;ensure(20);text(42,y,account.status==='cancelled'?'ANULADA':'PAGADA',14,true,'0.65 0.22 0.12')}
 end();
 const objects=['<< /Type /Catalog /Pages 2 0 R >>','', '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>','<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>','<< /Type /XObject /Subtype /Image /Width '+logo.width+' /Height '+logo.height+' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter [/ASCIIHexDecode /DCTDecode] /Length '+(logo.hex.length+1)+' >>\nstream\n'+logo.hex+'>\nendstream'];let kids=[];for(const page of pages){const i=objects.length+1;kids.push(i+' 0 R');objects.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> /XObject << /Logo 5 0 R >> >> /Contents '+(i+1)+' 0 R >>','<< /Length '+page.length+' >>\nstream\n'+page+'\nendstream')}objects[1]='<< /Type /Pages /Kids ['+kids.join(' ')+'] /Count '+pages.length+' >>';
 let file='%PDF-1.4\n',offsets=[0];for(let i=0;i<objects.length;i++){offsets.push(file.length);file+=(i+1)+' 0 obj\n'+objects[i]+'\nendobj\n'}const xref=file.length;file+='xref\n0 '+(objects.length+1)+'\n0000000000 65535 f \n';for(let i=1;i<offsets.length;i++)file+=String(offsets[i]).padStart(10,'0')+' 00000 n \n';file+='trailer\n<< /Size '+(objects.length+1)+' /Root 1 0 R >>\nstartxref\n'+xref+'\n%%EOF';return new TextEncoder().encode(file)
}
export function downloadPDF(a){const blob=new Blob([createPDF(a)],{type:'application/pdf'});download(blob,a.number+'.pdf')}
export function download(blob,name){const url=URL.createObjectURL(blob),anchor=document.createElement('a');anchor.href=url;anchor.download=name;document.body.append(anchor);anchor.click();anchor.remove();setTimeout(()=>URL.revokeObjectURL(url),2000)}
