const header = await f.native({
    title: 'Передать из Python строки спецификации',
    language: 'python',
    code: 'native_send({"label": "Щит", "qty": 17, "gaps": [None, False, 0], "raw": bytes([2,3,4])})',
    save_as: 'src61'
});
const node = await f.native({
    ...f.saved(header), title: 'Проверить типы и пересчитать суммы в Node',
    language: 'node',
    code: 'const sheet61 = nativeValues.src61;\nif (sheet61.label !== "Щит" || sheet61.gaps[0] !== null || sheet61.gaps[1] !== false || sheet61.gaps[2] !== 0 || sheet61.raw[2] !== 4) throw Error("type");\nnativeSend({text: sheet61.label, amount: sheet61.qty * 3});',
    save_as: 'row61'
});
const ps = await f.native({
    ...f.saved(node),title: 'Вывести проверенный итог в PowerShell',
    language:'powershell',
    code: '[Console]::WriteLine($NativeValues.row61.text + " " + $NativeValues.row61.amount)'
});
assure(asText(ps).trim() === 'Щит 51','roundtrip ' + asText(ps).slice(-110));
const clash = await Promise.allSettled([
    f.native({title:'Не перезаписывать сохранённую версию',language:'node',code:'nativeSend(0)',save_as:'row61'}),
    f.native({title:'Проверить незаданный результат',language:'python',code:'pass',save_as:'missing61'})
]);
assure(clash.every(x => x.status === 'rejected'),'refused');
store('pin61', f.saved(node));
text(['ACCEPT61','Python → Node → PowerShell',asText(ps).trim(),'refused=2']);
