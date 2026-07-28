#include <stdio.h>

int main(void)
{
  int N, K;
  scanf("%d%d", &N, &K);
  printf("%d\n", (N-2)/(K-1)+1);
}
