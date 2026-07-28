#include <stdio.h>

int main()
{
  int n;
  scanf("%d", &n);
  
  char s[n+1];
  scanf("%s", s);
  
  int cnt = 0;
  for (int i = 0, j = 0; i < n; i++)
    s[i] == 'R' && s[j++] == 'W' && cnt++;
  
  printf("%d", cnt);
  return 0;
}