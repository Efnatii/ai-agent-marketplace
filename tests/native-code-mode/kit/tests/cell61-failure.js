const bad=await f.native({title:'Проверить отказ сверки в отдельной ячейке',language:'python',code:'raise ValueError("K-61")'})
    .then(()=>null, e=>e);
assure(bad?.reply?.isError && bad.kind==='process','original failure '+String(bad));
assure(bad.reply.structuredContent?.native_view?.show_error===true,'no signal');
text(['ACCEPT61',bad.kind,'stored failure available']);
