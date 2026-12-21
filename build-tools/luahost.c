/* Minimal LuaJIT host: runs a Lua script with the lua51.dll of Path of Building. arg[1..] go to the script. */
#include <stdio.h>
typedef struct lua_State lua_State;
__declspec(dllimport) lua_State *luaL_newstate(void);
__declspec(dllimport) void luaL_openlibs(lua_State *L);
__declspec(dllimport) int luaL_loadfile(lua_State *L, const char *f);
__declspec(dllimport) int lua_pcall(lua_State *L, int n, int r, int e);
__declspec(dllimport) const char *lua_tolstring(lua_State *L, int i, size_t *len);
__declspec(dllimport) void lua_createtable(lua_State *L, int a, int h);
__declspec(dllimport) void lua_pushstring(lua_State *L, const char *s);
__declspec(dllimport) void lua_rawseti(lua_State *L, int i, int n);
__declspec(dllimport) void lua_setfield(lua_State *L, int i, const char *k);
#define LUA_GLOBALSINDEX (-10002)
int main(int argc, char **argv){
    if(argc<2){fprintf(stderr,"usage: luahost script.lua [args]\n");return 2;}
    lua_State *L=luaL_newstate(); luaL_openlibs(L);
    lua_createtable(L,argc,0);
    for(int i=1;i<argc;i++){lua_pushstring(L,argv[i]);lua_rawseti(L,-2,i-1);}
    lua_setfield(L,LUA_GLOBALSINDEX,"arg");
    if(luaL_loadfile(L,argv[1]) || lua_pcall(L,0,0,0)){fprintf(stderr,"%s\n",lua_tolstring(L,-1,0));return 1;}
    return 0;
}
