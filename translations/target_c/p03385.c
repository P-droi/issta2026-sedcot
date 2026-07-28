#include <stdio.h>

int main(void)
{
  char S[4];
  scanf("%s", S);
  printf("%s\n", S[0]+S[1]+S[2] == 'b'*3 ? "Yes" : "No");
}
