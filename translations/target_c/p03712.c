#include <stdio.h>
 
int main(){
  int h, w;  scanf("%d %d", &h, &w);
  char field[103][103];
  for(int i=0; i<h; i++)
    scanf("%s", field[i]);
  for(int i=0; i<w+2; i++)  printf("#");  puts("");
  for(int i=0; i<h; i++)
    printf("#%s#\n", field[i]);
  for(int i=0; i<w+2; i++)  printf("#");  puts("");
 
  return 0;
}