// Read-only 26C60 capability query. Reports status only, never a display ID.
// Static checks confirmed the system function looks up a display and returns a flag.
// Run: clang -Wall -Wextra -Werror -framework CoreGraphics experiments/display-gainmap-capability.c -o /tmp/display-gainmap-capability && /tmp/display-gainmap-capability
#include <CoreGraphics/CoreGraphics.h>
#include <dlfcn.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
typedef bool (*ReadOnlyQuery)(CGDirectDisplayID);
int main(void) {
  CGDirectDisplayID displays[16]; uint32_t n=0;
  if(CGGetOnlineDisplayList(16,displays,&n)!=kCGErrorSuccess)return 1;
  void *lib=dlopen("/System/Library/PrivateFrameworks/SkyLight.framework/Versions/A/SkyLight",RTLD_LOCAL|RTLD_LAZY);
  if(!lib)return 2;
  ReadOnlyQuery q=(ReadOnlyQuery)dlsym(lib,"SLSDisplaySupportsNonCompositingGainMapMode");
  if(!q)return 3;
  unsigned activeExternal=0;
  for(uint32_t i=0;i<n;i++)if(CGDisplayIsBuiltin(displays[i])) {
    printf("built_in=%u active=%u asleep=%u main=%u mirrored=%u gainmap_capability=%s\n",
           CGDisplayIsBuiltin(displays[i])!=0,CGDisplayIsActive(displays[i])!=0,
           CGDisplayIsAsleep(displays[i])!=0,CGDisplayIsMain(displays[i])!=0,
           CGDisplayIsInMirrorSet(displays[i])!=0,q(displays[i])?"yes":"no");
  } else if(CGDisplayIsActive(displays[i])) activeExternal++;
  printf("active_external_count=%u\n",activeExternal);
 return 0;
}