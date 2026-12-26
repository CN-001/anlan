#pragma once
// Read fixed records from the original, immutable project chunks, including rows
// marked deleted. Physical row IDs remain aligned with SHP record order.
static string decode_field(const string& text,unsigned cp){
    if(text.empty())return {};
    int n=int(text.size());
    int m=MultiByteToWideChar(cp,MB_ERR_INVALID_CHARS,text.data(),n,nullptr,0);
    if(m<=0)throw runtime_error("invalid DBF encoding");
    wstring w(m,0);
    if(!MultiByteToWideChar(cp,MB_ERR_INVALID_CHARS,text.data(),n,w.data(),m))throw runtime_error("DBF conversion");
    int bytes=WideCharToMultiByte(CP_UTF8,0,w.data(),m,nullptr,0,nullptr,nullptr);
    string out(bytes,0);
    if(!bytes||!WideCharToMultiByte(CP_UTF8,0,w.data(),m,out.data(),bytes,nullptr,nullptr))throw runtime_error("DBF UTF8");
    return out;
}
void attributes(const fs::path& path,const fs::path& key,const string& encoding){
    const map<string,unsigned> pages={{"utf8",65001},{"gb18030",54936},{"cp1252",1252}};
    if(!pages.contains(encoding))throw runtime_error("choose utf8, gb18030 or cp1252");
    unsigned cp=pages.at(encoding);
    DB db(path,true);
    auto id=lower(utf(key));
    sqlite3_stmt* raw=nullptr;
    if(sqlite3_prepare_v2(db.db,"SELECT seq,data FROM chunks JOIN files ON files.id=chunks.id WHERE chunks.id=? AND files.type='DBF' ORDER BY seq",-1,&raw,nullptr))
        throw runtime_error(sqlite3_errmsg(db.db));
    unique_ptr<sqlite3_stmt,decltype(&sqlite3_finalize)> stmt(raw,sqlite3_finalize);
    if(sqlite3_bind_text(raw,1,id.c_str(),-1,SQLITE_STATIC))throw runtime_error("DBF key");
    int seq=0,remaining=0;
    const char* cursor=nullptr;
    auto take=[&](int n){
        string result;
        while(n){
            if(!remaining){
                if(sqlite3_step(raw)!=SQLITE_ROW||sqlite3_column_int(raw,0)!=seq++)throw runtime_error("missing or short DBF");
                cursor=static_cast<const char*>(sqlite3_column_blob(raw,1));remaining=sqlite3_column_bytes(raw,1);
                if(!cursor||!remaining)throw runtime_error("empty DBF chunk");
            }
            int m=(std::min)(n,remaining);
            result.append(cursor,m);cursor+=m;remaining-=m;n-=m;
        }
        return result;
    };
    auto header=take(32);
    uint32_t n=0;uint16_t start=0,width=0;
    memcpy(&n,header.data()+4,4);memcpy(&start,header.data()+8,2);memcpy(&width,header.data()+10,2);
    if(start<65||(start-33)%32||width<2)throw runtime_error("unsupported DBF layout");
    auto cell=[&](string value){
        if(value.find_first_of("\t\n\r\0",0,4)!=string::npos)throw runtime_error("control character in TSV");
        return decode_field(value,cp);
    };
    vector<int> sizes;
    int stride=1;
    string columns="record\tdeleted";
    for(int i=0;i<(start-33)/32;i++){
        auto field=take(32);
        int size=static_cast<unsigned char>(field[16]);
        if(!size||string("CNFLD").find(field[11])==string::npos)throw runtime_error("unsupported DBF field");
        columns+="\t"+cell(field.substr(0,strnlen(field.data(),11)));
        sizes.push_back(size);stride+=size;
    }
    if(stride!=width||take(1)[0]!=13)throw runtime_error("DBF layout mismatch");
    cout<<columns<<'\n';
    for(uint64_t i=1;i<=n;i++){
        auto row=take(width);
        if(row.front()!=' '&&row.front()!='*')throw runtime_error("DBF deletion flag");
        string out=to_string(i)+(row.front()=='*'?"\t1":"\t0");
        size_t pos=1;
        for(auto len:sizes){
            string value=row.substr(pos,len);pos+=len;
            auto first=value.find_first_not_of(' ');
            if(first==string::npos)value.clear();
            else value=value.substr(first,value.find_last_not_of(' ')-first+1);
            out+='\t';out+=cell(value);
        }
        cout<<out<<'\n';
    }
}
