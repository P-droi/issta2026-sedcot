#include<stdio.h>
#include<string.h>

int main(void){
    char t[200200];
    scanf("%s",t);
    for(char *c = t;*c;c++)if(*c == '?')*c = 'D';
    printf("%s",t);
}