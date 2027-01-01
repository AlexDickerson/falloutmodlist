"""Compile the actual patched audio loop against fake manager and graph objects."""
import subprocess
import sys
from pathlib import Path

from apply import MODULE, render

path = Path(sys.argv[1]) / MODULE
code = path.read_text(encoding="utf-8")
try:
    render(code)
except ValueError:
    pass
else:
    raise AssertionError("Reapplication should fail")


def part(start, end):
    i = code.index(start)
    return code[i:code.index(end, i)]
assert code.count('s_ready.store(true)')==2
assert '->Stop(' not in code
assert 's_change.Notify(!a_id)' in code
test=r'''
#include "OutputChange.h"
#include <cassert>
#include <string>
#include <vector>
#include <utility>
using namespace Addictol::audioSwitchDetail;
using namespace std::literals;
enum class SoundFlags { kPrepared=16,kRetire=1024,kFading=2048 };
struct Flags {
    unsigned bits;
    bool all(SoundFlags f){return bits & unsigned(f);}
    void reset(SoundFlags f){bits &= ~unsigned(f);}
    void set(SoundFlags f){bits |= unsigned(f);}
};
struct Sound {Flags flags; void Stop(bool)=delete;};
namespace RE {
struct BSAudioManager {
    std::vector<std::pair<int,Sound*>> soundMap;
    static BSAudioManager* GetSingleton();
} manager;
BSAudioManager* BSAudioManager::GetSingleton(){return &manager;}
}
struct Graph {bool m_valid=true;} graph;
Graph* s_pendingGraph{};
uint64_t now=1,s_drainDeadline{}, kDrainTimeoutMs=3000;
uint64_t GetTickCount64(){return now;}
OutputChange s_change;
enum class Phase {kIdle,kDraining};
Phase s_phase{};
std::atomic_bool s_ready{},s_shutdown{};
std::wstring s_target,s_boundEndpoint=L"A";
namespace endpoint {bool s_client=true;std::wstring id=L"A";auto Current(){return id;}}
bool enabled=true,build=true;
int live{},swaps{},logs{},signals{};
void s_signal(){++signals;}
namespace REX {template<class...A>void INFO(A...){++logs;}}
auto GetAudio(RE::BSAudioManager* m){return enabled?m:nullptr;}
Graph* BuildGraph(){if(!build)return nullptr;assert(!live);++live;return &graph;}
void ReleaseGraph(Graph* g){assert(g && live==1);--live;}
void Swap(RE::BSAudioManager*,RE::BSAudioManager*){
    assert(live==1);--live;++swaps;s_pendingGraph=nullptr;
    s_boundEndpoint=s_target;s_change.Finish();
}
'''+part('[[nodiscard]] static bool HasPreparedSounds','static void CopyReverb')+part('static void CancelPending()', '// XAudio2 engine thread')+r'''
int main(){
    Sound active{{2064}},late{{16}},retiring{{1024}};
    auto& map=RE::manager.soundMap;
    map={{1,&active},{2,nullptr},{3,&retiring}};
    HKSignal();s_ready=true;HKSignal();assert(!logs&&!live&&active.flags.bits==2064);
    endpoint::id=L"B";
    for(int i=0;i<3;i++){s_change.Notify(false);HKSignal();now+=90;}
    now+=109;HKSignal();assert(!live);now++;HKSignal();
    assert(live&&active.flags.bits==1040&&s_change.retired==1);
    map.emplace_back(4,&late);HKSignal();assert(live&&s_change.retired==2);
    endpoint::id=L"C";s_change.Notify(false);HKSignal();assert(!live&&!swaps);
    now+=200;HKSignal();assert(live);now+=3000;HKSignal();
    assert(!live&&!swaps&&logs==1);
    endpoint::id.clear();s_change.Notify(true);HKSignal();now+=200;HKSignal();
    assert(!live&&logs==2);now+=1000;HKSignal();assert(logs==2);
    endpoint::id=L"A";s_change.Notify(false);HKSignal();now+=200;HKSignal();
    assert(live);map.clear();HKSignal();assert(swaps==1&&!live);
    s_change.Notify(false);HKSignal();now+=300;HKSignal();assert(!live);
    enabled=false;s_change.Notify(true);HKSignal();now+=200;HKSignal();assert(!live);
    enabled=true;build=false;now+=1000;HKSignal();assert(!live);
    build=true;now+=2000;HKSignal();assert(live);endpoint::id=L"D";HKSignal();
    assert(!live&&swaps==1);now+=4000;HKSignal();HKSignal();assert(swaps==2);
    s_change.Notify(true);HKSignal();now+=200;HKSignal();HKSignal();assert(swaps==3);
    s_shutdown=true;s_change.Notify(true);HKSignal();now+=500;HKSignal();assert(!live);
    OutputChange retry;
    for(auto delay:{1,2,4,8,16,30,30}){retry.Retry(1);assert(retry.due==1+delay*1000ULL);}
    retry.Notify(true);retry.Finish();assert(retry.Poll(1)&&retry.forced);
}
'''

Path("mock.cpp").write_text(test, encoding="utf-8")
subprocess.run(["cl", "/nologo", "/std:c++20", "/EHsc", "/W4",
                "/I" + str(path.parent), "mock.cpp"], check=True)
subprocess.run([Path.cwd() / "mock.exe"], check=True)
print("Audio loop mock passed")
