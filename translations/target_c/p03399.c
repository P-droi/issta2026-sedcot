#include <stdio.h>
#include <math.h>

int main(void) {
  int A, B, C, D;
  scanf("%d %d %d %d", &A, &B, &C, &D);
  printf("%d\n", (int)(fmin(A, B) + fmin(C, D)));

  return 0;
}
