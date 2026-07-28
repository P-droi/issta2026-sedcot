#include <stdio.h>

int main(void){
  int n;
char s[2];
  
  int i;
  int x = 0;
  
  scanf("%d", &n);
  for (i = 0; i < n; i++) {scanf("%s", s);if (s[0]=='Y')x++;
  }
  puts(x ? "Four": "Three");
  return 0;

}
