#include <stdio.h>

int main() {
  int w, h, n;
  scanf("%d %d %d", &w, &h, &n);

  int i, xl=0, xr=w, yd=0, yu=h;
  for (i=0; i<n; i++) {
    int x, y, a;
    scanf("%d %d %d", &x, &y, &a);

    if (a==1 && xl<x) xl=x; 
    else if (a==2 && xr>x) xr=x; 
    else if (a==3 && yd<y) yd=y; 
    else if (a==4 && yu>y) yu=y; 
  }

  int W=(xr-xl), H=(yu-yd);
  printf("%d\n", W<=0 || H<=0 ? 0: W*H);
  return 0;
}